# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Turn the remesher's JSON report into rows for the panel and into the
Copy Report text. No bpy in here."""

import json
import platform
import re

# Characters per line of a warning where the panel's width is not known:
# panel labels don't wrap, and the sidebar is about this wide at its default
# size.  The panel itself wraps to its real width in pixels.
WARNING_WIDTH = 36
# Share of the surface farther than one quad width from the result at or
# above which the Missing parts row says it (the core's
# LargeSurfaceLossShare, src/AutoRemesher/remesh.h).
LARGE_SURFACE_LOSS_SHARE = 0.1

STATUS_TEXT = {
    "ok": "Done",
    "cancelled": "Cancelled",
    "failed": "Failed",
    "invalid_input": "Invalid input",
}


def offers_fold_repair(report):
    """Whether the run found folded input and did not repair it."""
    return (report.get("status") == "ok"
            and int(report.get("diagnostics", {}).get("input_fold_clusters", 0)) > 0
            and not report.get("parameters", {}).get("repair_folds"))


def spike_text(diagnostics):
    """How many spike tips were lowered and the largest drop in quad edges."""
    spikes = int(diagnostics.get("input_fold_spikes", 0))
    if not spikes:
        return "0"
    return "%d, tip lowered by up to %.1f quads" % (spikes, float(diagnostics.get("input_fold_spike_drop_quads", 0.0)))


# The core warns above this share of Target Quads added by its small-part
# floor (floorExtraWarningShare in remesh.cpp).
FLOOR_EXTRA_SHARE = 0.25


# The core's GuideNotFollowedShare (remesh.h): a guide with less of its
# length along output edges than this was not followed.
GUIDE_NOT_FOLLOWED_SHARE = 0.5
BREAK_KIND_TEXT = (("pole", "pole", "poles"), ("turn", "turn", "turns"), ("gap", "gap", "gaps"))


def _plural(count, one, many):
    return "%d %s" % (count, one if count == 1 else many)


def guide_counts(report):
    """(unbroken, broken, not followed, {kind: breaks}) over the report's
    guides (cores from interface 1.20, run with the guide edges), or None. A
    guide is unbroken when one edge loop runs along all of it (closed on a
    closed guide), broken where that loop stops, not followed when no quad
    edges run along most of it."""
    guides = report.get("guides")
    if not guides:
        return None
    unbroken = broken = lost = 0
    kinds = {}
    for guide in guides:
        if guide.get("followed_share", 0.0) < GUIDE_NOT_FOLLOWED_SHARE:
            lost += 1
        elif guide.get("unbroken"):
            unbroken += 1
        else:
            broken += 1
            for stop in guide.get("breaks", []):
                kinds[stop.get("kind", "pole")] = kinds.get(stop.get("kind", "pole"), 0) + 1
    return unbroken, broken, lost, kinds


def guide_break_points(report):
    """Where the edge loops along the followed guides stop, as (x, y, z) in
    the result mesh's own coordinates (the panel draws them as dots)."""
    points = []
    for guide in report.get("guides") or []:
        if guide.get("followed_share", 0.0) < GUIDE_NOT_FOLLOWED_SHARE or guide.get("unbroken"):
            continue
        points.extend(tuple(float(c) for c in stop["at"]) for stop in guide.get("breaks", []) if len(stop.get("at", ())) == 3)
    return points


def guide_text(report):
    """The panel's sentence on the guides, or None (no guides, or a core that
    does not measure them)."""
    counts = guide_counts(report)
    if counts is None:
        return None
    unbroken, broken, lost, kinds = counts
    total = unbroken + broken + lost
    if total == 1:
        if unbroken:
            text = "The guide came out as one unbroken edge loop."
        elif broken:
            text = "The guide is broken at %s." % _plural(sum(kinds.values()), "place", "places")
        else:
            text = "The guide was not followed: no quad edges run along most of it."
    else:
        text = "%d of %d guides came out as one unbroken edge loop." % (unbroken, total)
        if broken:
            text += " %s broken at %s in all." % ("1 is" if broken == 1 else "%d are" % broken,
                                                  _plural(sum(kinds.values()), "place", "places"))
        if lost:
            text += " %s not followed: no quad edges run along most of %s." % (
                "1 was" if lost == 1 else "%d were" % lost, "it" if lost == 1 else "them")
    if broken:
        parts = [_plural(kinds[kind], one, many) for kind, one, many in BREAK_KIND_TEXT if kinds.get(kind)]
        text += " Red dots mark the breaks (%s) while the eye icon next to Guides is on." % ", ".join(parts)
    return text


def summary_rows(report):
    """(label, value, is_problem) rows for a report dict from --report-json."""
    rows = []
    output = report.get("output", {})
    target = report.get("parameters", {}).get("target_quads", 0)
    if report.get("status") == "ok":
        quads = output.get("quads", 0)
        ratio = " (%d%%)" % round(100.0 * quads / target) if target else ""
        # Marked when the small-part floor added over a quarter of the target:
        # the core's warning says why (cores before 2026-11 don't report it).
        floor_share = report.get("diagnostics", {}).get("floor_extra_quad_share", 0.0)
        rows.append(("Quads", "%d of %d target%s" % (quads, target, ratio), floor_share > FLOOR_EXTRA_SHARE))

        def count(label, value):
            rows.append((label, str(value), value > 0))

        count("Non-quads", output.get("non_quads", 0))
        # Only parts that were closed in the input can get a hole; an open
        # mesh's own borders are not counted.
        islands = report.get("islands", {})
        if islands.get("closed_in_input", 0):
            holes = islands.get("holes", 0)
            rows.append(("Holes", "%d (%d open edges)" % (holes, islands.get("hole_edges", 0))
                         if holes else "0", holes > 0))
        # Mirror symmetry (interface 1.19): the planes and whether the halves
        # joined everywhere on them; since 1.22 also the count the side was
        # run again at because the first run left a hole by the plane.
        mirror = report.get("symmetry")
        if mirror:
            planes = ", ".join(part.upper() for part in mirror.get("planes", "").split(",") if part)
            gaps = mirror.get("open_seam_edges", 0)
            text = "%s, %d open seam edges" % (planes, gaps) if gaps else planes + ", welded"
            retried = mirror.get("hole_retry_target_quads", 0)
            if retried:
                text += ", run again at %d quads to close a hole" % retried
            rows.append(("Symmetry", text, gaps > 0))
        # Handles (tunnels) against the input, per island; reports from cores
        # before interface 1.7 don't have them.
        if "handles_lost" in islands:
            lost, added = islands.get("handles_lost", 0), islands.get("handles_added", 0)
            parts = (["%d lost" % lost] if lost else []) + (["%d added" % added] if added else [])
            rows.append(("Handles", ", ".join(parts) if parts else "as input", bool(parts)))
        count("Non-manifold edges", output.get("non_manifold_edges", 0))
        count("Non-manifold vertices", output.get("non_manifold_vertices", 0))
        count("Winding flips", output.get("orientation_flips", 0))
        # Folded faces: a corner turned inwards, or a quad folded under both
        # diagonals (twisted).  Cores before interface 1.11 count only the
        # first, which misses most twisted quads.
        folded = output.get("folded_or_twisted_faces", output.get("folded_faces", 0))
        twisted = output.get("twisted_quads", 0)
        rows.append(("Folded faces", "%d (%d twisted)" % (folded, twisted) if twisted else str(folded), folded > 0))
        # How the guides came out (cores from interface 1.20): unbroken = one
        # edge loop along all of the guide, closed on a closed guide.
        guides = guide_counts(report)
        if guides is not None:
            unbroken, broken, lost, _kinds = guides
            rows.append(("Guides", "%d of %d unbroken" % (unbroken, unbroken + broken + lost), bool(broken or lost)))
        # The core's input cleanup: faces that use a vertex twice and
        # duplicate triangles it removed, open seams it welded, pinched vertices it split, islands with almost no area
        # for their length (zero-width slivers) it left out, triangles on a zero-length edge it dropped and
        # triangles it turned to match their neighbours.  Not a problem, only
        # reported.
        diagnostics = report.get("diagnostics", {})
        fixes = []
        welded = int(diagnostics.get("input_welded_edges", 0))
        if welded:
            fixes.append("%d seam edges welded" % welded)
        repeated = int(diagnostics.get("input_repeated_corner_triangles", 0))
        if repeated:
            fixes.append("%d faces with a repeated vertex removed" % repeated)
        duplicates = int(diagnostics.get("input_duplicate_triangles", 0))
        if duplicates:
            fixes.append("%d duplicate faces removed" % duplicates)
        split = int(diagnostics.get("input_split_vertices", 0))
        if split:
            fixes.append("%d pinched vertices split" % split)
        slivers = int(diagnostics.get("input_sliver_islands", 0))
        if slivers:
            fixes.append("%d zero-width sliver islands left out" % slivers)
        dropped = int(diagnostics.get("input_dropped_triangles", 0))
        if dropped:
            fixes.append("%d degenerate triangles removed" % dropped)
        flipped = int(diagnostics.get("input_flipped_triangles", 0))
        if flipped:
            fixes.append("%d triangles turned" % flipped)
        if fixes:
            rows.append(("Input cleanup", ", ".join(fixes), False))
        # Folded input: spots where a brush folded the surface over itself.
        # Counted in faces: a repair can split one spot into several smaller
        # ones, so spots before minus spots after says little.
        spots = int(diagnostics.get("input_fold_clusters", 0))
        if spots and report.get("parameters", {}).get("repair_folds"):
            faces = int(diagnostics.get("input_folded_triangles", 0))
            faces_left = int(diagnostics.get("input_folded_triangles_after", 0))
            left = int(diagnostics.get("input_fold_clusters_after", 0))
            rows.append(("Folds repaired", "%d of %d faces" % (max(faces - faces_left, 0), faces), False))
            if faces_left:
                rows.append(("Folds left", "%d faces in %d spots" % (faces_left, left), True))
            if report.get("parameters", {}).get("flatten_spikes"):
                rows.append(("Spikes flattened", spike_text(diagnostics), False))
    islands = report.get("islands", {})
    empty = islands.get("without_output", 0)
    rows.append(("Empty islands", "%d of %d" % (empty, islands.get("input", 0)), empty > 0))
    # Parts of the input farther than three quad widths from the result: a
    # limb, vine or spike that came out missing.  Older workers don't send it.
    lost = report.get("lost_parts")
    # Since interface 1.14 also the share of the surface farther than one
    # quad width: a large share is the first thing to say.
    if report.get("status") == "ok" and lost is not None:
        far = int(lost.get("far_input_vertices", 0))
        share = float(lost.get("uncovered_area_share", 0.0))
        text = "up to %d quad widths" % int(lost.get("farthest_input_quad_widths", 0)) if far else "none"
        if share >= LARGE_SURFACE_LOSS_SHARE:
            text = "%d %% of the surface" % round(100 * share) + (", " + text if far else "")
        rows.append(("Missing parts", text, far > 0 or share >= LARGE_SURFACE_LOSS_SHARE))
    seconds = report.get("time", {}).get("total_seconds")
    if seconds is not None:
        rows.append(("Time", "%.1f s" % seconds, False))
    return rows


# What the add-on copied from the original onto the result (report["kept"]):
# (singular, plural) for counted kinds, one word for edge marks.
KEPT_TEXT = (
    ("materials", ("material", "materials")),
    ("face_sets", ("face set", "face sets")),
    ("vertex_groups", ("vertex group", "vertex groups")),
    ("colors", ("colour attribute", "colour attributes")),
    ("uv_maps", ("UV map", "UV maps")),
    ("sharp", "sharp edges"),
    ("crease", "creases"),
    ("seam", "seams"),
)


def kept_text(kept):
    """"2 materials, 1 vertex group, seams" for report["kept"]."""
    parts = []
    for key, words in KEPT_TEXT:
        count = int(kept.get(key, 0))
        if count:
            parts.append("%d %s" % (count, words[count != 1]) if isinstance(words, tuple) else words)
    return ", ".join(parts)


# A run shows the note below its progress bar from this many seconds on.
RUNNING_NOTE_SECONDS = 30


def running_note(seconds):
    """Note under a long run's progress bar, or None for a short one.  There
    is deliberately no time limit: a fixed limit would also stop large runs
    that are only slow, and Esc or Cancel stops any run at once."""
    if seconds < RUNNING_NOTE_SECONDS:
        return None
    minutes, rest = divmod(int(seconds), 60)
    elapsed = "%d min %02d s" % (minutes, rest) if minutes else "%d s" % rest
    return ("Running for %s. There is no time limit: it runs until it finishes or you press Cancel "
            "or Esc. A lower Target Quads runs faster" % elapsed)


def wrap(text, width=WARNING_WIDTH, measure=len):
    """A panel text wrapped to the panel's width: greedily by words, so that
    measure(line) <= width; a word wider than that is split.  By default in
    characters; the panel passes its width in pixels and a font measure."""
    lines, line = [], ""
    for word in text.split():
        candidate = line + " " + word if line else word
        if measure(candidate) <= width:
            line = candidate
            continue
        if line:
            lines.append(line)
        while len(word) > 1 and measure(word) > width:
            cut = 1
            while measure(word[:cut + 1]) <= width:
                cut += 1
            lines.append(word[:cut])
            word = word[cut:]
        line = word
    if line:
        lines.append(line)
    return lines


def summary_columns(rows, width, space, pad, measure=len):
    """Lay summary rows out in two columns of a panel row `width` wide, split
    with `space` between them and `pad` of each label kept for its margin:
    (factor, [(label lines, value lines, is_problem)]).  The label column is
    as wide as the widest label, at most 60 %; a value or label wider than its
    column wraps, so nothing is cut off with an ellipsis."""
    usable = max(width - space, 1)
    # One pixel more than the widest label: Blender rounds column widths down.
    labels = max((measure(label) for label, _, _ in rows), default=0) + pad + 1
    factor = min(max(labels / usable, 0.2), 0.6)
    label_width = usable * factor - pad
    value_width = usable * (1 - factor) - pad
    return factor, [(wrap(label, label_width, measure) or [""], wrap(value, value_width, measure) or [""], problem)
                    for label, value, problem in rows]


def warning_lines(report, width=WARNING_WIDTH, measure=len):
    """(text, first, is_problem) lines for the report's warnings, wrapped to
    the panel's width; first marks the line that starts a warning or a hint."""
    lines = []

    def add(text, problem):
        for i, line in enumerate(wrap(text, width, measure)):
            lines.append((line, i == 0, problem))

    for warning in report.get("warnings", []):
        add(warning, True)
    marks = report.get("input", {}).get("feature_edges", 0) - report.get("input", {}).get("ignored_feature_edges", 0)
    guides = min(report.get("guide_edges", 0), marks)
    if report.get("status") == "ok" and marks > guides:
        add("Followed %d marked edges (Follow Marks%s). If you don't want quads along them, untick "
            "Follow Marks and remesh again." % (marks - guides, ", besides the guides" if guides else ""), False)
    if report.get("status") == "ok" and guides > 0:
        measured = guide_text(report)
        if measured is None:
            # A core before interface 1.20 does not say how the guides came out.
            add("Used %d guide edges: quads run along the guides, but on detailed shapes they are often "
                "not one closed edge loop." % guides, False)
        else:
            unbroken, broken, lost, _kinds = guide_counts(report)
            add(measured, bool(broken or lost))
            if broken:
                add("A break is where Alt+click in Edit Mode stops selecting the loop: a pole (a vertex "
                    "with 3 or 5 edges) on the guide, a turn where the loop leaves it, or a gap. On detailed "
                    "sculpts a few breaks are normal; poles tend to sit where a guide bends sharply.", False)
        add("To remesh without the guides, click the X next to Draw Guide (Clear Guides) and "
            "remesh again.", False)
    if report.get("modifiers"):
        add(report["modifiers"], False)
    if report.get("kept"):
        add("Copied from the original: %s." % kept_text(report["kept"]), False)
    if report.get("status") == "ok" and report.get("islands", {}).get("holes", 0):
        add("Another Target Quads value may close them. To see the holes: Tab into "
            "Edit Mode, press 1 for vertex select, then Select > Select All by Trait "
            "> Non Manifold.", False)
    if report.get("status") == "ok" and report.get("diagnostics", {}).get("thin_parts_warned"):
        add("To thicken a part: Tab into Edit Mode, select it, press Alt+S "
            "(Shrink/Fatten) and move the mouse outwards.", False)
    if offers_fold_repair(report):
        diagnostics = report.get("diagnostics", {})
        add("Folded input: %d faces in %d spots, where the surface folds over "
            "itself. The quads there may come out messy or with holes."
            % (int(diagnostics.get("input_folded_triangles", 0)),
               int(diagnostics.get("input_fold_clusters", 0))), True)
    elif report.get("status") == "ok" and report.get("parameters", {}).get("repair_folds"):
        diagnostics = report.get("diagnostics", {})
        faces_left = int(diagnostics.get("input_folded_triangles_after", 0))
        if faces_left:
            add("%d folded faces in %d spots could not be repaired safely and were left "
                "as they were." % (faces_left, int(diagnostics.get("input_fold_clusters_after", 0))), False)
        spikes = int(diagnostics.get("input_fold_spikes", 0))
        if spikes:
            add("Flattening spikes changed the shape: %d spike tips were lowered to their base, "
                "the farthest by %.1f quad edges." % (spikes, float(diagnostics.get("input_fold_spike_drop_quads", 0.0))), False)
    return lines


def fold_offer_lines(width=WARNING_WIDTH, measure=len):
    """The hint above the Repair Folds and Re-run button, wrapped."""
    return wrap("Repair Folds and Re-run smooths out only those spots, in the copy "
                "the remesher works on, and remeshes again. Your original object "
                "is not changed.", width, measure)


# Copy Report: one text block with what a bug report needs.  Never mesh data;
# paths lose the user's name (redact).  The worker log is capped twice: the
# worker keeps its last 40 lines (worker.RemeshJob), the copy its last
# COPY_LOG_CHARS characters of those.
# Stall warning: the worker prints a progress line whenever the percentage
# or the step changes, so a long silence means one step is either slow or
# stuck, and the two cannot be told apart from outside.  The panel warns when
# the silence is STALL_MARGIN times the longest silent step measured for the
# run's target, and never before STALL_MINIMUM_SECONDS.  Measured with
# tools/bench/progress_probe.py on a 4-vCPU box (2026-11-04, Quality): the
# longest silence was 1-4 s up to 30,000 quads, 36-87 s at 100,000, 114 s at
# 200,000 and 380 s at 400,000 (all "Correcting field curl", one solve,
# except 87 s "Cleaning up triangles"); 200,000 to 400,000 grows as
# target^1.75.  It only warns: a run is stopped only by Cancel or Esc.
STALL_MINIMUM_SECONDS = 300.0
STALL_REFERENCE_QUADS = 400_000
STALL_REFERENCE_SECONDS = 380.0
STALL_EXPONENT = 1.75
STALL_MARGIN = 3.0
# A silence also counts as normal while it is shorter than this many times
# the run's time before it: a slower computer or a larger input stretches
# the earlier steps as well.
STALL_ELAPSED_FACTOR = 2.0


def stall_seconds(target_quads, before=0.0):
    """How long a run with this Target Quads may go without a progress line
    before the panel warns; `before` is the run's time before the silence."""
    longest = STALL_REFERENCE_SECONDS * (max(int(target_quads), 1) / STALL_REFERENCE_QUADS) ** STALL_EXPONENT
    return max(STALL_MINIMUM_SECONDS, STALL_MARGIN * longest, STALL_ELAPSED_FACTOR * before)


def _minutes(seconds):
    minutes = int(seconds // 60)
    return "%d min" % minutes if minutes < 120 else "%d h %02d min" % divmod(minutes, 60)


def stall_note(silent, elapsed, target_quads, step=""):
    """Warning under the progress bar when the worker has printed no progress
    for longer than stall_seconds(), else None.  `silent` is the time since
    its last progress line, `elapsed` the run's time so far."""
    if silent < stall_seconds(target_quads, elapsed - silent):
        return None
    where = " in \"%s\"" % step if step else ""
    return ("No progress for %s%s, far longer than any step took in our tests at this Target Quads. "
            "It may be stuck: press Cancel and lower Target Quads, or wait, as it can still finish"
            % (_minutes(silent), where))


def stall_status(silent, elapsed, target_quads):
    """Short form for the status bar, or "" while there is progress."""
    if silent < stall_seconds(target_quads, elapsed - silent):
        return ""
    return "no progress for %s, may be stuck" % _minutes(silent)


COPY_LOG_CHARS = 4000
_USER_DIRECTORY = re.compile(r"(?i)(/home/|/Users/|[A-Z]:[\\/]+(?:Users|Documents and Settings)[\\/]+)[^/\\\s\"']+")


def redact(text, home=None):
    """`text` with the home folder written as ~ and any other user's folder
    name (/home/<name>, /Users/<name>, C:\\Users\\<name>) as <user>."""
    home = (home or "").rstrip("/\\")
    if len(home) > 1:
        for variant in {home, home.replace("\\", "/"), home.replace("/", "\\")}:
            text = re.sub(re.escape(variant) + r"(?![^/\\\s\"'])", "~", text, flags=re.IGNORECASE)
    return _USER_DIRECTORY.sub(lambda m: m.group(1) + "<user>", text)


def system_text():
    """The operating system, its version and the processor type, without the
    computer's name: "Linux 6.8.0 x86_64 (Ubuntu 24.04.1 LTS)"."""
    name = platform.system() or "unknown system"
    if name == "Darwin":
        text = "macOS %s" % (platform.mac_ver()[0] or platform.release())
    elif name == "Windows":
        text = "Windows %s (%s)" % (platform.release(), platform.version())
    else:
        text = "%s %s" % (name, platform.release())
    text += " " + (platform.machine() or "")
    if name == "Linux":
        try:
            text += " (%s)" % platform.freedesktop_os_release().get("PRETTY_NAME", "?")
        except (AttributeError, OSError):
            pass
    return text.strip()


def _value_text(value):
    if isinstance(value, float):
        return "%g" % value
    if isinstance(value, (list, tuple, set)):
        return "+".join(sorted(str(v) for v in value)) or "none"
    return str(value)


def copy_text(status, message, report, info):
    """The Copy Report text for the run the panel shows.

    `report` is the remesher's report dict (None when the worker died before
    writing one); `info` a dict: addon_build, worker_build, blender, system,
    settings (name -> value of the panel's settings for that run), and, for
    the last run of this session only, input_triangles and log (the worker's
    last lines).  home: the folder redact() writes as ~."""
    report = report or {}
    lines = ["Quadami report"]
    lines.append("Result: %s%s" % (STATUS_TEXT.get(status, status), ": " + message if message else ""))
    lines.append("Add-on build: %s" % info.get("addon_build", "unknown"))
    worker_build = info.get("worker_build")
    lines.append("Remesher build: %s" % ("same" if worker_build == info.get("addon_build")
                                         else worker_build or "unknown"))
    lines.append("Blender: %s" % info.get("blender", "unknown"))
    lines.append("System: %s" % info.get("system", "unknown"))
    settings = info.get("settings") or {}
    if settings:
        lines.append("Settings: " + ", ".join("%s=%s" % (name, _value_text(settings[name])) for name in sorted(settings)))
    source = report.get("input", {})
    triangles = source.get("triangles", info.get("input_triangles"))
    if triangles is not None:
        parts = ["%d triangles" % triangles]
        if "vertices" in source:
            parts.append("%d vertices" % source["vertices"])
        if "input" in report.get("islands", {}):
            parts.append("%d islands" % report["islands"]["input"])
        if source.get("feature_edges"):
            parts.append("%d marked edges (%d ignored)" % (source["feature_edges"], source.get("ignored_feature_edges", 0)))
        lines.append("Input: " + ", ".join(parts))
    if report:
        lines.append("Result box:")
        for label, value, problem in summary_rows(report):
            lines.append("  %s%s: %s" % ("! " if problem else "", label, value))
        warnings = [" ".join(text for text, _, _ in group) for group in _grouped(warning_lines(report, 10 ** 6))]
        for warning in warnings:
            lines.append("  - " + warning)
        steps = report.get("time", {}).get("steps", [])
        if steps:
            lines.append("Steps: " + ", ".join("%s %.2f s" % (s.get("name", "?"), float(s.get("seconds", 0.0)))
                                               for s in steps))
    log = info.get("log")
    if log is not None:
        log = log.strip()
        if len(log) > COPY_LOG_CHARS:
            log = "..." + log[-COPY_LOG_CHARS:]
        lines.append("Remesher output (last lines):")
        lines.extend("  " + line for line in (log.splitlines() or ["(none)"]))
    else:
        lines.append("Remesher output: not kept (only for the last run since Blender started)")
    if report:
        lines.append("Full report: " + json.dumps(report, sort_keys=True, separators=(",", ":")))
    return redact("\n".join(lines) + "\n", info.get("home"))


def _grouped(lines):
    """warning_lines() rows grouped into one list per warning or hint."""
    groups = []
    for line in lines:
        if line[1] or not groups:
            groups.append([])
        groups[-1].append(line)
    return groups
