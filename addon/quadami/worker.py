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

"""Run one remesh in a separate process and collect its result.

No bpy in here, so the same code runs inside Blender and in plain Python
(tests, scripts). The worker process is the Qt-free AutoRemesher CLI
(src/cli), bundled with the add-on in bin/ when it was packaged with one:

    autoremesher-cli -i in.obj -o out.obj --report-json report.json --stdin-control ...

The Qt app's headless mode takes the same arguments and also works.

- progress: the CLI prints "42% done. <step>" lines on stdout;
- cancel: write "cancel" to its stdin; the core stops at its next cancel point,
  which can take a few seconds inside one solve, so the process is only killed
  after CANCEL_GRACE_SECONDS;
- result: the OBJ it writes plus the JSON report (schema
  autoremesher.remesh-result, docs/INTERFACE.md section 3.1).
"""

import collections
import json
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time

import numpy as np

CANCEL_GRACE_SECONDS = 5.0
SUPPORTED_INTERFACE_MAJOR = 1

# The core's MaximumTargetQuadCount and ApproximatePeakBytesPerQuad
# (src/AutoRemesher/remesh.h; test_worker.py checks they agree), and the count
# above which autoremesher-cli warns and the panel asks first.
MAXIMUM_TARGET_QUADS = 2_000_000
PEAK_BYTES_PER_QUAD = 22e3
LARGE_TARGET_QUADS = 200_000

def _meminfo_available(text):
    """Bytes of MemAvailable in /proc/meminfo text, or None."""
    match = re.search(r"^MemAvailable:\s+(\d+) kB", text, re.MULTILINE)
    return int(match.group(1)) * 1024 if match else None


def _vm_stat_available(text):
    """Bytes free, inactive, speculative or purgeable in macOS vm_stat output, or None."""
    page = re.search(r"page size of (\d+) bytes", text)
    if not page:
        return None
    pages = 0
    found = False
    for name in ("free", "inactive", "speculative", "purgeable"):
        match = re.search(r"^Pages %s:\s+(\d+)\." % name, text, re.MULTILINE)
        if match:
            pages += int(match.group(1))
            found = True
    return pages * int(page.group(1)) if found else None


def available_memory_bytes():
    """Memory a new process can take without swapping, or None if unknown.

    Blender's own memory is already taken out, so this is what the worker
    gets. Linux: MemAvailable; Windows: available physical memory; macOS:
    free, inactive, speculative and purgeable pages.
    """
    try:
        if os.name == "nt":
            import ctypes

            class MemoryStatusEx(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

            status = MemoryStatusEx()
            status.dwLength = ctypes.sizeof(MemoryStatusEx)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return None
            return int(status.ullAvailPhys)
        if os.path.exists("/proc/meminfo"):
            with open("/proc/meminfo", encoding="ascii") as f:
                return _meminfo_available(f.read())
        if shutil.which("vm_stat"):
            output = subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=5).stdout
            return _vm_stat_available(output)
    except (OSError, ValueError, subprocess.SubprocessError, AttributeError):
        return None
    return None


def peak_memory_bytes(target_quads):
    """The worker's approximate peak memory for a Target Quads value."""
    return target_quads * PEAK_BYTES_PER_QUAD


# Parameter name in the report JSON -> CLI flag.
PARAMETER_FLAGS = {
    "target_quads": "--target-quads",
    "adaptivity": "--adaptivity",
    "anisotropy": "--anisotropy",
    "edge_scaling": "--edge-scaling",
    "sharp_edge_degrees": "--sharp-edge",
    "smooth_normal_degrees": "--smooth-normal",
    "resolution": "--resolution",
    "quad_smoothing": "--quad-smoothing",
    "surface_fit": "--surface-fit",
}

# Options of one run that are not panel settings -> CLI flag.  repair_folds
# is offered by the panel after a run that found folded input, flatten_spikes
# (only with repair_folds) next to it.
RUN_FLAGS = {
    "repair_folds": "--fold-repair",
    "flatten_spikes": "--flatten-spikes",
    "lost_parts_reference": "--lost-parts-reference",
    "symmetry": "--symmetry",
    "symmetry_center": "--symmetry-center",
}

# The interface version that brought --lost-parts-reference; an older
# configured worker would reject the flag.
LOST_PARTS_REFERENCE_INTERFACE = (1, 12)

# The interface version that brought --input-cache, and how the report's
# message starts when a run left the mesh to a cache file that could not
# give it (the core's InputCacheUnusableMessage).
INPUT_CACHE_INTERFACE = (1, 16)
# The interface version that brought --symmetry and --symmetry-center.
SYMMETRY_INTERFACE = (1, 17)
INPUT_CACHE_UNUSABLE = "input cache unusable"

# The interface version that brought --plan-output, --plan-cover-output and
# --wait-after-plan: a run that plans itself, waits, and goes on when told
# (RemeshJob.resume()), and the fraction of its progress at which the plan is
# ready (the core's PlanReadyProgress).
PLAN_WAIT_INTERFACE = (1, 18)
PLAN_READY_FRACTION = 0.5
_WAITING_LINE = 'Waiting for "continue"'

# The interface version that brought --guide-edges (the report's "guides").
GUIDE_REPORT_INTERFACE = (1, 20)

_PROGRESS_LINE = re.compile(r"^(\d+)% done\.(?: (.*))?$")


class Outcome:
    """What a finished job hands back.

    status is the report's status ("ok", "invalid_input", "cancelled",
    "failed"); when the process left no report it is "cancelled" after a
    cancel and "failed" otherwise. The mesh arrays are set only for "ok".
    """

    def __init__(self, status, message="", report=None, positions=None,
                 face_sizes=None, face_indices=None, log="", plan=None):
        self.status = status
        self.message = message
        self.report = report
        self.positions = positions        # float64 (V, 3)
        self.face_sizes = face_sizes      # uint32 (F,)
        self.face_indices = face_indices  # uint32 (sum of face_sizes,)
        self.log = log                    # last lines the worker printed
        self.plan = plan                  # Plan, for a plan job only

    @property
    def ok(self):
        return self.status == "ok"


class Plan:
    """The core's plan of a run (--plan-only, RemeshPlan in remesh.h).

    edge: float32 (V,) planned quad edge per input vertex, in its units,
    0 on a left-out island; island: int64 (V,) index into the per-island
    arrays share, floor and left_out; quads: the target it was planned at.
    """

    def __init__(self, edge, island, islands, quads, edge_scaling=1.0, cover=None):
        self.edge = edge
        # PlanCover, or None (a worker from before it, or no island solved).
        self.cover = cover
        self.island = island
        self.share = np.array([i["area_share"] for i in islands], dtype=np.float64)
        self.floor = np.array([i["floor_quads"] for i in islands], dtype=np.float64)
        self.left_out = np.array([bool(i["left_out"]) for i in islands], dtype=bool)
        self.quads = int(quads)
        self.edge_scaling = edge_scaling if edge_scaling > 0 else 1.0

    def island_quads(self, quads):
        """Planned quads of each island at Target Quads `quads`."""
        q = np.maximum(quads * self.share, self.floor) / (self.edge_scaling ** 2)
        return np.where(self.left_out, 0.0, q)

    def floor_parts(self, quads):
        """(islands, quads) the core's small-part floor adds at Target Quads
        `quads`: islands whose share is below their floor, and what the
        floor adds over their share."""
        raised = (~self.left_out) & (quads * self.share < self.floor)
        extra = (self.floor[raised] - quads * self.share[raised]).sum() / (self.edge_scaling ** 2)
        return int(raised.sum()), float(extra)

    def planned_quads(self, quads):
        return float(self.island_quads(quads).sum())

    def edge_at(self, quads):
        """The planned edge per vertex at another Target Quads: each island's
        edges go with 1 / sqrt(its quads)."""
        q0, q = self.island_quads(self.quads), self.island_quads(quads)
        factor = np.ones(len(q0))
        ok = (q0 > 0) & (q > 0)
        factor[ok] = np.sqrt(q0[ok] / q[ok])
        return self.edge * factor[self.island].astype(np.float32)


class PlanCover:
    """The mesh the plan was made on and the continuous cover's map on it
    (--plan-cover-output, PlanCover in remesh.h).

    positions: float32 (V, 3); triangles: int32 (F, 3); uvs: float32 (F, 3, 2),
    each corner in its triangle's chart, one unit one quad of its island's
    planned count; island: int64 (F,) into the Plan's island arrays.
    """

    def __init__(self, positions, triangles, uvs, island):
        self.positions = positions
        self.triangles = triangles
        self.uvs = uvs
        self.island = island


def read_plan_cover(path, plan_block, islands):
    """The PlanCover in path, with the counts of the report's plan block."""
    n, f = int(plan_block["cover_vertices"]), int(plan_block["cover_triangles"])
    raw = np.fromfile(path, dtype="<u4")
    if raw.size != 3 * n + 3 * f + 6 * f + f:
        raise ValueError("the plan cover has %d values, the report says %d vertices and %d triangles"
                         % (raw.size, n, f))
    positions = raw[:3 * n].view("<f4").reshape(n, 3).copy()
    at = 3 * n
    triangles = raw[at:at + 3 * f].astype(np.int32).reshape(f, 3)
    at += 3 * f
    uvs = raw[at:at + 6 * f].view("<f4").reshape(f, 3, 2).copy()
    island = raw[at + 6 * f:].astype(np.int64)
    if f and (triangles.max() >= n or island.max() >= islands):
        raise ValueError("the plan cover names a vertex or an island it does not have")
    return PlanCover(positions, triangles, uvs, island)


def read_plan(path, report, cover_path=None):
    """The Plan in path (float32 edges, then uint32 islands, little-endian)
    with the islands of report["plan"], and the PlanCover in cover_path if
    given and the report has one."""
    plan = report["plan"]
    n = int(plan["vertices"])
    raw = np.fromfile(path, dtype="<u4")
    if raw.size != 2 * n:
        raise ValueError("the plan has %d values, the report says 2 x %d" % (raw.size, n))
    islands = plan["islands"]
    island = raw[n:].astype(np.int64)
    if n and (island.max() >= len(islands)):
        raise ValueError("the plan names an island the report does not have")
    parameters = report.get("parameters", {})
    cover = None
    if cover_path is not None and "cover_triangles" in plan:
        cover = read_plan_cover(cover_path, plan, len(islands))
    return Plan(raw[:n].view("<f4").copy(), island, islands, parameters.get("target_quads", 0),
                parameters.get("edge_scaling", 1.0), cover)


def write_obj(path, positions, triangles, marked_edges=None):
    """positions (V, 3) float, triangles (F, 3) int, marked_edges (E, 2) int
    vertex pairs, all 0-based. Marked edges go out as `l a b` lines, which
    the CLI keeps as creases."""
    positions = np.asarray(positions, dtype=np.float64).reshape(-1, 3)
    triangles = np.asarray(triangles, dtype=np.int64).reshape(-1, 3)
    with open(path, "w", encoding="ascii", newline="\n") as f:
        # 9 significant digits round-trip Blender's float32 coordinates.
        np.savetxt(f, positions, fmt="v %.9g %.9g %.9g")
        np.savetxt(f, triangles + 1, fmt="f %d %d %d")
        if marked_edges is not None and len(marked_edges):
            np.savetxt(f, np.asarray(marked_edges, dtype=np.int64).reshape(-1, 2) + 1, fmt="l %d %d")


def write_lines(path, edges):
    """Edges (E, 2) int vertex pairs, 0-based, as OBJ line elements `l a b`."""
    with open(path, "w", encoding="ascii", newline="\n") as f:
        np.savetxt(f, np.asarray(edges, dtype=np.int64).reshape(-1, 2) + 1, fmt="l %d %d")


def read_obj(path):
    """Read the CLI's polygon OBJ: returns positions, face_sizes, face_indices."""
    coords = []
    sizes = []
    indices = []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("v "):
                coords.extend(float(x) for x in line.split()[1:4])
            elif line.startswith("f "):
                corners = line.split()[1:]
                sizes.append(len(corners))
                indices.extend(int(c.split("/")[0]) - 1 for c in corners)
    return (np.array(coords, dtype=np.float64).reshape(-1, 3),
            np.array(sizes, dtype=np.uint32),
            np.array(indices, dtype=np.uint32))


CLI_NAME = "autoremesher-cli"


def bundled_executable():
    """Where a packaged add-on keeps its CLI (addon/package.py)."""
    name = CLI_NAME + (".exe" if os.name == "nt" else "")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "bin", name)


def _usable(path):
    if not path or not os.path.isfile(path):
        return False
    if os.access(path, os.X_OK):
        return True
    if os.name == "nt" or path != bundled_executable():
        return False
    # Blender unpacks extensions with Python's zipfile, which drops the
    # executable bit on Linux and macOS.
    try:
        os.chmod(path, os.stat(path).st_mode | 0o111)
    except OSError:
        return False
    return os.access(path, os.X_OK)


def find_executable(configured=""):
    """The CLI from the add-on preferences, $AUTOREMESHER_EXECUTABLE, the copy
    bundled with the add-on, or autoremesher-cli on PATH, as an absolute path
    (the worker runs in its own temporary folder)."""
    for candidate in (configured, os.environ.get("AUTOREMESHER_EXECUTABLE", ""), bundled_executable()):
        if _usable(candidate):
            return os.path.abspath(candidate)
    found = shutil.which(CLI_NAME)
    return os.path.abspath(found) if found else None


BUILD_ID_FILE = "build-id.txt"
_version_outputs = {}


def addon_build_id():
    """The build id addon/package.py stored with the add-on (commit and date,
    cmake/BuildId.cmake); "dev" when it runs from the source tree."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), BUILD_ID_FILE),
                  "r", encoding="utf-8") as f:
            return f.read().strip() or "dev"
    except OSError:
        return "dev"


def _version_output(executable):
    """What `executable --version` prints, "" if it does not run. Cached per
    file, so the UI can ask on every redraw and a rebuilt program is asked again."""
    try:
        stat = os.stat(executable)
    except (OSError, TypeError):
        return ""
    key = (executable, stat.st_mtime_ns, stat.st_size)
    if key not in _version_outputs:
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        try:
            output = subprocess.run([executable, "--version"], capture_output=True, timeout=5,
                                    env=worker_environment(os.environ), creationflags=creationflags,
                                    text=True, encoding="utf-8", errors="replace").stdout
        except (OSError, subprocess.SubprocessError):
            output = ""
        _version_outputs[key] = output
    return _version_outputs[key]


def worker_build_id(executable):
    """The build id `executable --version` reports, or None (a build from
    before build ids, the Qt app, or a program that does not run)."""
    match = re.search(r"\(build ([^,)]+)", _version_output(executable))
    return match.group(1).strip() if match else None


def worker_interface(executable):
    """(major, minor) of the remesh interface `executable --version` reports,
    or None (a build from before it said so, or the Qt app)."""
    match = re.search(r"remesh interface (\d+)\.(\d+)", _version_output(executable))
    return (int(match.group(1)), int(match.group(2))) if match else None


def worker_environment(environ):
    """The worker's environment: Blender's, minus what would confuse the CLI.

    The configured executable may be the Qt app, so Qt always gets the
    offscreen platform. Inside a Snap (Blender's is one), library paths into
    the snap are dropped, so the worker loads the system TBB (and Qt) it was
    built against. LD_LIBRARY_PATH is colon-separated on every platform that
    reads it, so it is split on ":" and not os.pathsep (";" on Windows).
    """
    env = dict(environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    snap = env.get("SNAP")
    if snap and "LD_LIBRARY_PATH" in env:
        kept = [p for p in env["LD_LIBRARY_PATH"].split(":")
                if p and not p.startswith(snap.rstrip("/") + "/") and p != snap]
        if kept:
            env["LD_LIBRARY_PATH"] = ":".join(kept)
        else:
            del env["LD_LIBRARY_PATH"]
    return env


class RemeshJob:
    """One remesh in a child process. Not thread-safe: drive it from one thread.

    start(), then call poll() regularly (it never blocks) until done is true,
    then outcome(). cancel() may be called at any time.
    """

    def __init__(self, executable, positions, triangles, parameters, marked_edges=None, plan=False,
                 input_cache=None, wait_after_plan=False, guide_edges=None):
        self.executable = executable
        # The guides' edges (E, 2), 0-based into positions (--guide-edges):
        # only measured, for the report; to follow them they are in
        # marked_edges too. Workers before GUIDE_REPORT_INTERFACE reject it.
        self.guide_edges = guide_edges
        # A file the worker keeps the prepared input in (--input-cache,
        # input_cache.py). When it exists the mesh is not written out; if the
        # worker cannot use it, the job removes it and starts again once with
        # the mesh.
        self.input_cache = input_cache
        # True while the worker reads the mesh from that file alone.
        self.cache_only = False
        self._cache_checked = False
        # Only plan the run (--plan-only): the outcome carries a Plan, no mesh.
        self.plan = plan
        # A run that plans itself and then waits (--wait-after-plan): once
        # `waiting`, plan_outcome() has the plan and resume() lets the run go
        # on to its mesh, which outcome() then has as for any run.
        self.wait_after_plan = wait_after_plan and not plan
        self.waiting = False
        self.resumed = False
        self._plan_outcome = None
        self.positions = positions
        self.triangles = triangles
        self.marked_edges = marked_edges
        self.parameters = dict(parameters)
        self.fraction = 0.0
        self.step = ""
        self.cancel_requested = False
        self.killed = False
        self._cancel_time = None
        self._start_time = None
        self._process = None
        self._reader = None
        self._lines = queue.Queue()
        self._log = collections.deque(maxlen=40)
        self._workdir = None
        self._outcome = None
        self._progress_time = None

    def _path(self, name):
        return os.path.join(self._workdir, name)

    def start(self):
        flags = dict(PARAMETER_FLAGS, **RUN_FLAGS)
        unknown = set(self.parameters) - set(flags)
        if unknown:
            raise ValueError("unknown parameters: " + ", ".join(sorted(unknown)))
        self._workdir = tempfile.mkdtemp(prefix="quadami-")
        self.cache_only = bool(self.input_cache) and os.path.isfile(self.input_cache)
        self._launch(flags)

    def _launch(self, flags):
        args = [self.executable]
        if not self.cache_only:
            write_obj(self._path("input.obj"), self.positions, self.triangles, self.marked_edges)
            args += ["-i", self._path("input.obj")]
        if self.input_cache:
            args += ["--input-cache", self.input_cache]
        if self.guide_edges is not None and len(self.guide_edges) and not self.plan:
            write_lines(self._path("guides.txt"), self.guide_edges)
            args += ["--guide-edges", self._path("guides.txt")]
        args += ["-o", self._path("plan.bin" if self.plan else "output.obj"),
                 "--report-json", self._path("report.json"),
                 "--stdin-control"] + (["--plan-only"] if self.plan else [])
        if self.wait_after_plan:
            args += ["--plan-output", self._path("plan.bin"), "--plan-report-json", self._path("plan.json"),
                     "--plan-cover-output", self._path("plan-cover.bin"), "--wait-after-plan"]
        for name, value in self.parameters.items():
            if name == "target_quads":
                value = int(value)
            if isinstance(value, bool):
                value = "on" if value else "off"
            args += [flags[name], repr(value) if isinstance(value, float) else str(value)]
        env = worker_environment(os.environ)
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        self._process = subprocess.Popen(
            args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env=env, cwd=self._workdir, creationflags=creationflags,
            text=True, encoding="utf-8", errors="replace", bufsize=1)
        self._start_time = time.monotonic()
        self._reader = threading.Thread(target=self._read_output, daemon=True)
        self._reader.start()

    def _relaunch_if_cache_unusable(self):
        """After a run from the cache file alone ended: if the worker could
        not use the file, remove it and start again with the mesh. True if it
        started again."""
        if not self.cache_only or self.cancel_requested or self._cache_checked:
            return False
        self._cache_checked = True
        try:
            with open(self._path("report.json"), "r", encoding="utf-8") as f:
                report = json.load(f)
        except (OSError, ValueError):
            return False
        if report.get("status") != "invalid_input" or \
                not str(report.get("message", "")).startswith(INPUT_CACHE_UNUSABLE):
            return False
        for path in (self.input_cache, self._path("report.json")):
            try:
                os.remove(path)
            except OSError:
                pass
        for stream in (self._process.stdin, self._process.stdout):
            try:
                stream.close()
            except (OSError, ValueError):
                pass
        self.cache_only = False
        self._launch(dict(PARAMETER_FLAGS, **RUN_FLAGS))
        return True

    @property
    def elapsed(self):
        """Seconds since start() (0 before it)."""
        return 0.0 if self._start_time is None else time.monotonic() - self._start_time

    def _read_output(self):
        try:
            for line in self._process.stdout:
                self._lines.put(line.rstrip("\r\n"))
        except (OSError, ValueError):
            pass  # stdout closed by cleanup()
        self._lines.put(None)

    def poll(self):
        """Take in what the worker printed; kill it if a cancel is overdue."""
        while True:
            try:
                line = self._lines.get_nowait()
            except queue.Empty:
                break
            if line is None:
                continue
            if line == _WAITING_LINE and self.wait_after_plan and not self.resumed:
                self.waiting = True
                continue
            match = _PROGRESS_LINE.match(line)
            if match:
                self._progress_time = time.monotonic()
                self.fraction = max(self.fraction, min(int(match.group(1)), 100) / 100.0)
                if match.group(2):
                    self.step = match.group(2)
            elif line:
                self._log.append(line)
        if (self._cancel_time is not None and self._process.poll() is None
                and time.monotonic() - self._cancel_time > CANCEL_GRACE_SECONDS):
            self._process.kill()
            self.killed = True

    def plan_outcome(self):
        """Once `waiting`: an Outcome with the plan (status "ok"), or why
        there is none."""
        if self._plan_outcome is None:
            try:
                with open(self._path("plan.json"), "r", encoding="utf-8") as f:
                    report = json.load(f)
                self._plan_outcome = Outcome("ok", report.get("message", ""), report,
                                             plan=read_plan(self._path("plan.bin"), report,
                                                            self._path("plan-cover.bin")))
            except (OSError, ValueError, KeyError, TypeError) as error:
                self._plan_outcome = Outcome("failed", "no plan: %s" % error, log="\n".join(self._log))
        return self._plan_outcome

    def resume(self):
        """Lets a waiting run go on to its mesh. False if it could not be
        told (it has ended); then outcome() says why."""
        if not self.waiting or self.resumed:
            return False
        self.resumed = True
        self.waiting = False
        try:
            self._process.stdin.write("continue\n")
            self._process.stdin.flush()
        except (BrokenPipeError, OSError, ValueError):
            return False
        return True

    def cancel(self):
        if self.cancel_requested or self._process is None:
            return
        self.cancel_requested = True
        self._cancel_time = time.monotonic()
        try:
            self._process.stdin.write("cancel\n")
            self._process.stdin.flush()
        except (BrokenPipeError, OSError, ValueError):
            pass  # already exiting

    @property
    def silent(self):
        """Seconds since poll() last took in a progress line from the worker,
        or since start() before the first one (0 before start()).  The CLI
        prints one whenever the percentage or the step changes."""
        last = self._progress_time if self._progress_time is not None else self._start_time
        return 0.0 if last is None else time.monotonic() - last

    @property
    def done(self):
        """True once the worker has ended. Checking may start the worker again
        (without the cache file it could not use), and then it is False."""
        if (self._process is None or self._process.poll() is None or self._reader.is_alive()):
            return False
        return not self._relaunch_if_cache_unusable()

    def outcome(self):
        """Read the result once the job is done; removes the temporary folder."""
        if self._outcome is None:
            self.poll()
            try:
                self._outcome = self._collect()
            finally:
                self.cleanup()
        return self._outcome

    def _collect(self):
        code = self._process.returncode
        log = "\n".join(self._log)
        try:
            with open(self._path("report.json"), "r", encoding="utf-8") as f:
                report = json.load(f)
        except (OSError, ValueError):
            report = None
        if report is None:
            if self.cancel_requested:
                message = "killed after the cancel took longer than %g s" % CANCEL_GRACE_SECONDS \
                    if self.killed else "cancelled"
                return Outcome("cancelled", message, log=log)
            last = self._log[-1] if self._log else "no output"
            return Outcome("failed", "the remesher exited with code %s: %s" % (code, last), log=log)
        major = str(report.get("interface_version", "")).split(".")[0]
        if major != str(SUPPORTED_INTERFACE_MAJOR):
            return Outcome("failed", "the remesher speaks interface %s, this add-on %d.x"
                           % (report.get("interface_version"), SUPPORTED_INTERFACE_MAJOR),
                           report=report, log=log)
        status = report.get("status", "failed")
        message = report.get("message", "")
        if status != "ok":
            return Outcome(status, message, report=report, log=log)
        if self.plan:
            try:
                plan = read_plan(self._path("plan.bin"), report)
            except (OSError, ValueError, KeyError) as error:
                return Outcome("failed", "no plan: %s" % error, report=report, log=log)
            return Outcome("ok", message, report, log=log, plan=plan)
        try:
            positions, face_sizes, face_indices = read_obj(self._path("output.obj"))
        except OSError as error:
            return Outcome("failed", "no output mesh: %s" % error, report=report, log=log)
        if len(face_sizes) == 0:
            return Outcome("failed", "the output mesh has no faces", report=report, log=log)
        return Outcome("ok", message, report, positions, face_sizes, face_indices, log)

    def cleanup(self):
        """Stop the process if it still runs and remove the temporary folder."""
        if self._process is not None and self._process.poll() is None:
            self._process.kill()
            self._process.wait()
        if self._process is not None:
            for stream in (self._process.stdin, self._process.stdout):
                try:
                    stream.close()
                except (OSError, ValueError):
                    pass
        if self._workdir is not None:
            shutil.rmtree(self._workdir, ignore_errors=True)
            self._workdir = None


def remesh(executable, positions, triangles, parameters, on_progress=None, interval=0.05,
           marked_edges=None, plan=False, input_cache=None, guide_edges=None):
    """Blocking convenience wrapper: run a job to the end and return its Outcome.

    on_progress(fraction, step) may return True to request a cancel.
    """
    job = RemeshJob(executable, positions, triangles, parameters, marked_edges, plan=plan, input_cache=input_cache,
                    guide_edges=guide_edges)
    job.start()
    try:
        while not job.done:
            job.poll()
            if on_progress is not None and on_progress(job.fraction, job.step):
                job.cancel()
            time.sleep(interval)
        return job.outcome()
    finally:
        job.cleanup()
