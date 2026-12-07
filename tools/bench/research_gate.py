#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Kajetan Muczynski
"""Research gate of the experiment branch: every line and every reviewer's checker in one command.

    research_gate.py                      fast: the fixtures in gate/fixtures, against gate/expected-fast.json
    research_gate.py --run RUN_DIR SET --manifest FILE     a real run folder, against a manifest kept elsewhere
    options: --update (write the manifest instead of comparing), --only ID (one member), --list

Each member is an existing script. Its output is reduced to lines without run paths, timings and floating-point
values (verdict words and whole-number counters stay) and compared with the committed manifest. The gate is red
when any line differs in either direction, when a member exits with an error, or when a member's own hard rule is
broken (rules that hold whatever the manifest says). A change that is meant is committed with --update, so it
shows in the diff of the manifest. The members and what each one is are listed in gate/README.md.
"""
import difflib
import glob
import gzip
import json
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
PART_C = "review/2026-12-02-part-c"
STEP_Z = "review/2026-12-03-step-z"
REVIEW_Z = "review/2026-12-03-step-z-review"
PAPERS = "review/2026-12-07-papers"
ARMS = ("split", "snap", "mix10")

# id, command (with {run} and {set}), hard rules: text that must never appear in the output.
MEMBERS = [("E1 embedding", ["tmesh_embed.py", "{run}", "{set}", "--runs"], [])]
for arm in ARMS:
    MEMBERS.append((f"Z1 Z2 T1 step Z and map, {arm}", ["tmesh_zero.py", "{run}", "{set}", "--arm", arm, "--map", "--runs"],
                    [r"'triangles not positive': [1-9]", r"quads differ from the quantizer's\": [1-9]", r"\(T2\)': [1-9]"]))
    MEMBERS.append((f"Z3 paths, {arm}", ["tmesh_zero_paths.py", "{run}", "{set}", "--arm", arm, "--runs"], []))
MEMBERS += [
    # Addendum 12: the floor's line is T1s (Shen 2019's reference); T1f (against the surface triangle) is reported.
    ("T1f floor of the maps, and places against the grid", ["tmesh_floor.py", "{run}", "{set}", "--runs"],
     [r"T1s: triangles that fail[^:]*: [1-9]"]),
    ("replay of the quantizer against the binary", [f"{PART_C}/port_quantizer.py", "{run}", "{set}", "1000000", "1000000"], [r"DIFFERS"]),
    ("certificate of the numbers (first reviewer)", [f"{PART_C}/quadcert.py", "{run}", "{set}"], []),
    ("signed graph of the system", ["tmesh_signed.py", "{run}", "{set}"], []),
    ("own reader and own layout (step Z reviewer)", [f"{REVIEW_Z}/a_check.py", "--runs"], []),
    ("grid map check (step Z reviewer)", [f"{REVIEW_Z}/b_check.py", "--runs"], []),
    ("control: damages must be caught", [f"{STEP_Z}/damage.py", "{run}", "{set}", "--limit", "{damaged}"], []),
    ("control: the reviewer's mutations", [f"{REVIEW_Z}/a_mutate.py", "--limit", "{damaged}"], []),
    ("control: stage I numbers must fail Z3", ["tmesh_zero_paths.py", "{run}", "{set}", "--arm", "split", "--stage1", "--runs"], []),
    # Addendum 14. T2 is a hard line of the map members below; its control must fail it; a restart must be clean.
    ("control: T2 must fail without the node rule", ["tmesh_zero.py", "{run}", "{set}", "--map", "--inexact-nodes"],
     [r"T2 \([^)]*\) holds on (\d+) of \1 "]),
    ("control: a restart of step Z equals a fresh run", [f"{PAPERS}/restart_check.py", "{run}", "{set}"], [r"differs from a fresh one"]),
]
FLOAT = re.compile(r"(?<![\w.])-?(?:\d+\.\d+(?:e[-+]?\d+)?|\d+e[-+]?\d+|inf|nan)(?![\w.])")
TIMING = re.compile(r"\s+\d+(?:\.\d+)? s\b")


def reduce_output(text, run):
    lines = []
    for line in text.replace(run, "<run>").splitlines():
        line = FLOAT.sub("~", TIMING.sub("", line)).rstrip()
        if line:
            lines.append(line)
    return lines


def run_member(command, run, set_name):
    damaged = "6" if os.path.basename(run) == "fixtures" else "3"     # every fixture; the first three of a whole set
    argv = [sys.executable] + [a.format(run=run, set=set_name, damaged=damaged) for a in command]
    env = dict(os.environ, GATE_RUN=run, GATE_SET=set_name, PYTHONHASHSEED="0")
    done = subprocess.run(argv, cwd=HERE, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return done.returncode, done.stdout


CITATION = re.compile(r"\b([A-Z][a-zà-žA-Z-]+)(?:,? et al\.?| and [A-Z][a-zà-ž-]+)? \[?((?:19|20)\d\d)\b")
NO_NAMES = {"January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
            "December", "Blender", "Ubuntu", "Since", "In", "On", "Of", "The", "Kajetan", "Copyright", "Qt", "Python",
            "Proc", "Graph", "Section", "Version", "From", "Until", "By", "Windows", "Before", "After", "TODO", "SIGGRAPH"}


def register_check():
    """Rule 1 of docs/READING-REGISTER.md: a paper cited in this branch's docs has a row in the register."""
    base = subprocess.run(["git", "merge-base", "origin/master", "HEAD"], cwd=REPO, stdout=subprocess.PIPE, text=True).stdout.strip()
    names = subprocess.run(["git", "diff", "--name-only", base, "HEAD", "--", "docs"], cwd=REPO, stdout=subprocess.PIPE, text=True).stdout.split()
    register = open(os.path.join(REPO, "docs/READING-REGISTER.md")).read().split("\n")  # one table row is one line
    lines, cited = [], {}
    for name in sorted(names):
        path = os.path.join(REPO, name)
        if not name.endswith(".md") or name.endswith("READING-REGISTER.md") or not os.path.exists(path):
            continue
        for surname, year in CITATION.findall(open(path).read()):
            if surname not in NO_NAMES and int(year) <= 2025:
                cited.setdefault((surname, year), name)
    missing = [(s, y, where) for (s, y), where in sorted(cited.items()) if not any(s in row and y in row for row in register)]
    print(f"reading register: {sum(n.endswith('.md') for n in names)} files of this branch read, {len(cited)} papers cited (surname and year)")
    for s, y, where in missing:
        lines.append(f"no register row: {s} {y} (first seen in {where})")
    lines.append(f"citations without a register row: {len(missing)}")
    return 0, "\n".join(lines)


REPAIR = "repair of a cell's map on nested triangles (step T, W1 to W3)"


def unpack_fixtures(target):
    sets = set()
    for path in glob.glob(os.path.join(HERE, "gate/fixtures/*/*/*/*/stages.jsonl.gz")):
        relative = os.path.dirname(os.path.relpath(path, os.path.join(HERE, "gate/fixtures")))
        os.makedirs(os.path.join(target, relative), exist_ok=True)
        with open(os.path.join(target, relative, "stages.jsonl"), "wb") as out:
            out.write(gzip.open(path).read())
        sets.add(relative.split(os.sep)[0])
    return sorted(sets)


def main(argv):
    if "--list" in argv:
        print("\n".join(m[0] for m in MEMBERS) + "\nreading register\n" + REPAIR)
        return 0
    only = argv[argv.index("--only") + 1] if "--only" in argv else None
    scratch = tempfile.TemporaryDirectory()
    if "--run" in argv:
        jobs = [(argv[i + 1], argv[i + 2]) for i, a in enumerate(argv) if a == "--run"]
        manifest_path = argv[argv.index("--manifest") + 1]
    else:
        fixtures = os.path.join(scratch.name, "fixtures")     # a fixed last name: one member prints it
        jobs = [(fixtures, s) for s in unpack_fixtures(fixtures)]
        manifest_path = os.path.join(HERE, "gate/expected-fast.json")
    expected = json.load(open(manifest_path)) if os.path.exists(manifest_path) else {}
    got, red, rows = {}, [], []
    work = [(title, command, rules, run, s) for run, s in jobs for title, command, rules in MEMBERS]
    for title, command, rules, run, s in work:
        key = f"{s}: {title}"
        if only and only not in key:
            continue
        started = time.time()
        code, text = run_member(command, run, s)
        got[key] = reduce_output(text, run)
        broken = [r for r in rules if re.search(r, text)]
        if code != 0 or "Traceback (most recent call last)" in text:
            red.append(f"{key}: the member ended with an error (exit {code})\n    " + "\n    ".join(text.strip().splitlines()[-4:]))
        for r in broken:
            red.append(f"{key}: hard rule broken, the output contains /{r}/")
        rows.append((key, len(got[key]), time.time() - started))
        if "--update" in argv and "--run" in argv:
            # a whole set takes hours: keep what is done, so that a stopped run loses one member, not all
            with open(manifest_path + ".partial", "w") as out:
                json.dump(got, out, indent=0, sort_keys=True, ensure_ascii=False)
    if not only or only in "reading register":
        code, text = register_check()
        got["reading register"] = text.splitlines()
        rows.append(("reading register", len(got["reading register"]), 0.0))
        if not text.rstrip().endswith(": 0"):
            red.append("reading register: " + "; ".join(l for l in text.splitlines() if l.startswith("no register row")))
    if (not only or only in REPAIR) and "--run" not in argv:
        # Addendum 13a: cells on which Tutte's map cannot be held in doubles must fail before and pass after.
        started = time.time()
        done = subprocess.run([sys.executable, os.path.join(HERE, "tmesh_repair.py"), "30", "60"], capture_output=True, text=True)
        down = subprocess.run([sys.executable, os.path.join(HERE, "tmesh_repair.py"), "--down", "30"], capture_output=True, text=True)
        done.stdout, done.returncode = done.stdout + down.stdout + down.stderr, done.returncode or down.returncode
        got[REPAIR] = (done.stdout + done.stderr).splitlines()
        rows.append((REPAIR, len(got[REPAIR]), time.time() - started))
        for line in got[REPAIR]:
            if not re.search(r"has [1-9]\d* above .*; repaired: 0 above, .* border kept True(; own floor .*)?$", line):
                red.append(f"{REPAIR}: {line[:160]}")
        if done.returncode or len(got[REPAIR]) != 3:
            red.append(f"{REPAIR}: exit status {done.returncode}, {len(got[REPAIR])} lines")
    changed = []
    for key in sorted(set(got) | (set() if only else set(expected))):
        if got.get(key) != expected.get(key):
            changed.append(key)
    for key, n, seconds in rows:
        print(f"{'CHANGED' if key in changed else 'same   '}  {n:5d} lines  {seconds:5.0f} s  {key}")
    if "--update" in argv:
        expected.update(got)
        with open(manifest_path, "w") as out:
            json.dump(expected, out, indent=0, sort_keys=True, ensure_ascii=False)
            out.write("\n")
        print(f"\nmanifest written: {manifest_path} ({len(changed)} entries changed)")
        changed = []
    for key in changed:
        print(f"\n--- {key}")
        diff = difflib.unified_diff(expected.get(key, []), got.get(key, []), "expected", "now", lineterm="", n=0)
        print("\n".join(line[:400] for line in list(diff)[:60]))
    for line in red:
        print("\nRED  " + line)
    verdict = "RED" if (red or changed) else "GREEN"
    print(f"\nresearch gate: {verdict} ({len(rows)} members run, {len(changed)} differ from the manifest, {len(red)} hard failures)")
    return 1 if (red or changed) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
