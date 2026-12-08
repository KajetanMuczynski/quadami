#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Same bits on every platform (docs/TODO.md 2.9b): remesh a fixed set of inputs and compare.

    python3 ci/same_bits.py run <autoremesher-cli> <work-dir> <result.json>
    python3 ci/same_bits.py compare <result.json> <result.json> [...]

`run` remeshes each case and records the SHA-256 of the output OBJ and of each stage's diagnostics
(`--stage-diagnostics`, without times, memory and the input path). `compare` fails when any case's
output differs between the given results, and names the first stage that differs, so a failure says
where the platforms part: the sizing field, the frame field, the simplifier, the map, extraction.

The inputs are written here with + - * / and sqrt only (no sin or cos, which Python takes from the
platform's libm), so every platform remeshes the same bytes; `compare` checks that too. Two cases
use the repository's test meshes. A Markdown table goes to $GITHUB_STEP_SUMMARY when set.
"""
import hashlib
import json
import math
import os
import re
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, os.pardir, "tests", "data")
# Stage diagnostics that measure the machine, not the result.
MACHINE_KEY = re.compile(r"(_ms|_us|seconds|_bytes|rss|cpu|thread|wall|elapsed|^input$)")


class Mesh:
    def __init__(self):
        self.vertices, self.triangles, self._index = [], [], {}

    def vertex(self, key, position):
        if key not in self._index:
            self._index[key] = len(self.vertices)
            self.vertices.append(position)
        return self._index[key]

    def grid(self, tag, nu, nv, point, wrap_u=False, wrap_v=False):
        """A quad grid over (u, v) in [0, 1]^2, two triangles per cell, welded along wrapped sides."""
        def index(i, j):
            i = i % nu if wrap_u else i
            j = j % nv if wrap_v else j
            return self.vertex((tag, i, j), point(i / nu, j / nv))
        for i in range(nu):
            for j in range(nv):
                a, b, c, d = index(i, j), index(i + 1, j), index(i + 1, j + 1), index(i, j + 1)
                self.triangles += [(a, b, c), (a, c, d)]

    def text(self, float32=False):
        def coordinate(x):
            return struct.unpack("f", struct.pack("f", x))[0] if float32 else x
        lines = ["v %r %r %r\n" % tuple(coordinate(x) for x in v) for v in self.vertices]
        lines += ["f %d %d %d\n" % (a + 1, b + 1, c + 1) for a, b, c in self.triangles]
        return "".join(lines)


def circle(t):
    """A point on the unit circle from t in [0, 1): the rational parametrisation, no trigonometry.
    t in [0, 1) covers the circle once, unevenly, but smoothly."""
    s = 4.0 * t - 2.0  # [-2, 2): the stereographic parameter, plus the point at infinity by symmetry
    if s >= 0:
        u = s - 1.0  # [-1, 1)
        d = 1.0 + u * u
        return (1.0 - u * u) / d, 2.0 * u / d
    u = s + 1.0
    d = 1.0 + u * u
    return -(1.0 - u * u) / d, -2.0 * u / d


def cube_sphere(mesh, tag, n, radius, center=(0.0, 0.0, 0.0), bump=None):
    """A cube's six faces pushed onto a sphere, radius scaled by bump(x, y, z) on the unit sphere."""
    faces = [((1, 0, 0), (0, 1, 0), (0, 0, 1)), ((-1, 0, 0), (0, 0, 1), (0, 1, 0)),
             ((0, 1, 0), (0, 0, 1), (1, 0, 0)), ((0, -1, 0), (1, 0, 0), (0, 0, 1)),
             ((0, 0, 1), (1, 0, 0), (0, 1, 0)), ((0, 0, -1), (0, 1, 0), (1, 0, 0))]

    def point_on(f):
        normal, a, b = f

        def point(u, v):
            p = [normal[k] + (2.0 * u - 1.0) * a[k] + (2.0 * v - 1.0) * b[k] for k in range(3)]
            length = math.sqrt(p[0] * p[0] + p[1] * p[1] + p[2] * p[2])
            q = [x / length for x in p]
            r = radius * (bump(*q) if bump else 1.0)
            return tuple(center[k] + r * q[k] for k in range(3))
        return point

    for k, f in enumerate(faces):
        # Weld the cube's edges: key by the rounded position, not by the face.
        point = point_on(f)
        for i in range(n):
            for j in range(n):
                corners = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
                ids = []
                for ci, cj in corners:
                    p = point(ci / n, cj / n)
                    ids.append(mesh.vertex((tag, round(p[0], 9), round(p[1], 9), round(p[2], 9)), p))
                mesh.triangles += [(ids[0], ids[1], ids[2]), (ids[0], ids[2], ids[3])]
    return mesh


def blob(x, y, z):
    # Symmetric in x (x only squared), so the symmetry case has a real mirror plane.
    return 1.0 + 0.25 * x * x * y - 0.2 * y * z * z + 0.3 * z * z * z * (1.0 - x * x) + 0.15 * y * y * y


def torus(mesh, tag, major, minor, nu, nv):
    def point(u, v):
        cu, su = circle(u)
        cv, sv = circle(v)
        r = major + minor * cv
        return (r * cu, minor * sv, r * su)
    mesh.grid(tag, nu, nv, point, wrap_u=True, wrap_v=True)
    return mesh


def tube(mesh, tag, n_around, n_along):
    def point(u, v):
        c, s = circle(u)
        return (c, 2.0 * v, s)
    mesh.grid(tag, n_around, n_along, point, wrap_u=True)
    return mesh


def box(mesh, tag, n, half=(1.2, 0.8, 0.6)):
    """A box with half extents `half`: twelve sharp edges and eight corners."""
    faces = [((1, 0, 0), (0, 1, 0), (0, 0, 1)), ((-1, 0, 0), (0, 0, 1), (0, 1, 0)),
             ((0, 1, 0), (0, 0, 1), (1, 0, 0)), ((0, -1, 0), (1, 0, 0), (0, 0, 1)),
             ((0, 0, 1), (1, 0, 0), (0, 1, 0)), ((0, 0, -1), (0, 1, 0), (1, 0, 0))]
    for normal, a, b in faces:
        def point(u, v, normal=normal, a=a, b=b):
            return tuple(half[k] * (normal[k] + (2.0 * u - 1.0) * a[k] + (2.0 * v - 1.0) * b[k]) for k in range(3))
        for i in range(n):
            for j in range(n):
                ids = []
                for ci, cj in [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]:
                    p = point(ci / n, cj / n)
                    ids.append(mesh.vertex((tag, round(p[0], 9), round(p[1], 9), round(p[2], 9)), p))
                mesh.triangles += [(ids[0], ids[1], ids[2]), (ids[0], ids[2], ids[3])]
    return mesh


def cases():
    """(name, input text, CLI arguments). Each covers a different path of the core."""
    blob_mesh = cube_sphere(Mesh(), "b", 28, 1.0, bump=blob)
    two = cube_sphere(Mesh(), "a", 24, 1.0, bump=blob)
    cube_sphere(two, "s", 12, 0.3, center=(1.9, 0.1, -0.2))
    with open(os.path.join(DATA, "cad-csg-bracket-rot.obj")) as f:
        bracket = f.read()
    with open(os.path.join(DATA, "qex-oneway-sculpt-parts.obj")) as f:
        # Its per-corner vt lines are the test's map; the CLI reads the mesh only.
        sculpt = "".join(line for line in f if not line.startswith("vt"))
    return [
        ("blob_quality", blob_mesh.text(), ["--target-quads", "2000"]),
        ("blob_fast", blob_mesh.text(), ["--target-quads", "2000", "--resolution", "fast"]),
        # Blender hands the add-on float32 coordinates.
        ("blob_float32", blob_mesh.text(float32=True), ["--target-quads", "3000"]),
        ("blob_symmetry", blob_mesh.text(), ["--target-quads", "2000", "--symmetry", "x"]),
        ("blob_trace", blob_mesh.text(), ["--target-quads", "1500", "--extractor", "trace"]),
        ("torus", torus(Mesh(), "t", 1.0, 0.35, 96, 48).text(), ["--target-quads", "2000"]),
        ("open_tube", tube(Mesh(), "o", 96, 48).text(), ["--target-quads", "1500"]),
        ("box", box(Mesh(), "x", 16).text(), ["--target-quads", "1500"]),
        ("two_islands", two.text(), ["--target-quads", "2500"]),
        ("cad_bracket", bracket, ["--target-quads", "1000"]),
        ("sculpt_parts", sculpt, ["--target-quads", "3000", "--fold-repair", "on"]),
    ]


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def stage_hashes(path):
    """Per stage, in the order the stages first appear: the hash of its records without machine keys,
    sorted, since islands run in parallel and write their records in any order."""
    order, records = [], {}
    if not os.path.isfile(path):
        return []
    with open(path) as f:
        for line in f:
            record = json.loads(line)
            stage = record.get("stage", "?")
            clean = {k: v for k, v in record.items() if not MACHINE_KEY.search(k)}
            if stage not in records:
                order.append(stage)
                records[stage] = []
            records[stage].append(json.dumps(clean, sort_keys=True))
    return [[stage, sha256("\n".join(sorted(records[stage])).encode())] for stage in order]


def run(cli, work, result_path):
    os.makedirs(work, exist_ok=True)
    results = {"platform": os.environ.get("RUNNER_OS", sys.platform), "cases": {}}
    failed = []
    for name, text, arguments in cases():
        source = os.path.join(work, name + ".obj")
        output = os.path.join(work, name + "-quads.obj")
        stages = os.path.join(work, name + "-stages.jsonl")
        with open(source, "w", newline="\n") as f:
            f.write(text)
        for stale in (output, stages):
            if os.path.exists(stale):
                os.remove(stale)
        proc = subprocess.run([cli, "--input", source, "--output", output, "--stage-diagnostics", stages]
                              + arguments, capture_output=True, text=True)
        with open(os.path.join(work, name + ".log"), "w") as f:
            f.write(proc.stdout + proc.stderr)
        case = {"input": sha256(text.encode()), "rc": proc.returncode, "stages": stage_hashes(stages)}
        if os.path.isfile(output):
            with open(output, "rb") as f:
                case["output"] = sha256(f.read())
        else:
            case["output"] = None
            failed.append(name)
        results["cases"][name] = case
        print("%-14s rc %d  output %s" % (name, proc.returncode, (case["output"] or "missing")[:16]), flush=True)
    with open(result_path, "w") as f:
        json.dump(results, f, indent=1, sort_keys=True)
    if failed:
        sys.exit("FAIL: no output for " + ", ".join(failed))


def first_difference(a, b):
    """The first stage whose hash differs between two cases, by the first one's order."""
    other = dict((stage, h) for stage, h in b["stages"])
    for stage, h in a["stages"]:
        if other.get(stage) != h:
            return stage
    return "output only"


def compare(paths):
    results = []
    for path in paths:
        with open(path) as f:
            results.append(json.load(f))
    names = [r["platform"] for r in results]
    reference = results[0]
    lines = ["| case | " + " | ".join(names[1:]) + " |", "|---|" + "---|" * (len(names) - 1)]
    bad = 0
    for case in sorted(set().union(*(r["cases"] for r in results))):
        cells = []
        for other in results[1:]:
            a, b = reference["cases"].get(case), other["cases"].get(case)
            if a is None or b is None:
                cells.append("missing")
                bad += 1
            elif a["input"] != b["input"]:
                cells.append("input differs")
                bad += 1
            elif a["output"] is None or a["output"] != b["output"]:
                cells.append("differs from " + first_difference(a, b))
                bad += 1
            else:
                cells.append("same")
        lines.append("| %s | %s |" % (case, " | ".join(cells)))
    table = "Against %s:\n\n%s" % (names[0], "\n".join(lines))
    print(table)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as f:
            f.write("### Same bits on every platform\n\n%s\n\n" % table)
    if len(results) < 2:
        sys.exit("FAIL: need two results or more")
    if bad:
        sys.exit("FAIL: %d case(s) differ between platforms (docs/TODO.md 2.9b; README of thirdparty/samemath)" % bad)
    print("PASS: %d cases, the same output on %s" % (len(reference["cases"]), ", ".join(names)))


def main():
    if len(sys.argv) == 5 and sys.argv[1] == "run":
        run(os.path.abspath(sys.argv[2]), sys.argv[3], sys.argv[4])
    elif len(sys.argv) >= 3 and sys.argv[1] == "compare":
        compare(sys.argv[2:])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
