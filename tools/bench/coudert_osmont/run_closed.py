# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""coudert-osmont-baseline probe (docs/research/tracks/coudert-osmont-baseline.md, lane P): the published
quantizer of Coudert-Osmont et al. 2024 on set `closed`, given our own map before rounding.

    python3 tools/bench/coudert_osmont/run_closed.py run CLI QUANTIZATION QEX_MAP WORK_DIR OUT.jsonl  # resumable
    python3 tools/bench/coudert_osmont/run_closed.py summary OUT.jsonl                               # markdown

CLI is autoremesher-cli of this branch, QUANTIZATION the quantizer's own binary (built outside the repo,
nothing of it is in this repo), QEX_MAP tools/bench/bench/qex_map.cpp built against this branch's
libautoremesher_qex.a. Per mesh and target (corpus.json defaults): our pipeline writes its continuous map
(line 2), the quantizer runs on it with `-s 1 -r` (line 3), and the result is measured (lines 4, 5).
"""
import glob
import json
import math
import os
import subprocess
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import make_synthetic  # noqa: E402
import metrics  # noqa: E402

TIMEOUT_S = 900
TOL = 1e-6
FLAGS = ["--experiment=continuous_retarget=1", "--experiment=tmesh=1", "--experiment=tmesh_quantize=1",
         "--experiment=tmesh_geometry=1", "--resolution", "quality"]


def targets():
    with open(os.path.join(os.path.dirname(HERE), "corpus.json")) as f:
        return json.load(f)["sets"]["closed"]["targets"]


def read_cover(path):
    """Our AUTOREMESHER_COVER_DUMP stage file: 'v x y z'; 'f a b c  u v u v u v  k k k' (indices from 0)."""
    V, F, UV, K = [], [], [], []
    with open(path) as f:
        for line in f:
            t = line.split()
            if not t:
                continue
            if t[0] == "v":
                V.append([float(x) for x in t[1:4]])
            elif t[0] == "f":
                F.append([int(x) for x in t[1:4]])
                UV.append([float(x) for x in t[4:10]])
                K.append([int(x) for x in t[10:13]])
    return (np.array(V), np.array(F, dtype=np.int64), np.array(UV).reshape(-1, 3, 2),
            np.array(K, dtype=np.int64))


def write_seamless_obj(path, V, F, UV, K):
    with open(path, "w") as f:
        for p in V:
            f.write("v %r %r %r\n" % tuple(float(x) for x in p))
        for uv in UV.reshape(-1, 2):
            f.write("vt %r %r\n" % (float(uv[0]), float(uv[1])))
        for i, t in enumerate(F):
            f.write("f " + " ".join(f"{t[k] + 1}/{3 * i + k + 1}" for k in range(3)) + "\n")
        seen = set()
        for i, t in enumerate(F):
            for k in range(3):
                if K[i, k] != 0:
                    e = (min(t[k], t[(k + 1) % 3]), max(t[k], t[(k + 1) % 3]))
                    if e not in seen:
                        seen.add(e)
                        f.write(f"l {e[0] + 1} {e[1] + 1}\n")
    return len(seen)


def read_map_obj(path):
    """The quantizer's output: v, vt, 'f a/b a/b a/b', l."""
    V, VT, F, FT, L = [], [], [], [], []
    with open(path) as f:
        for line in f:
            t = line.split()
            if not t:
                continue
            if t[0] == "v":
                V.append([float(x) for x in t[1:4]])
            elif t[0] == "vt":
                VT.append([float(x) for x in t[1:3]])
            elif t[0] == "f":
                F.append([int(x.split("/")[0]) - 1 for x in t[1:]])
                FT.append([int(x.split("/")[1]) - 1 for x in t[1:]])
            elif t[0] == "l":
                ids = [int(x) - 1 for x in t[1:]]
                L += [(min(a, b), max(a, b)) for a, b in zip(ids, ids[1:])]
    F = np.array(F, dtype=np.int64)
    UV = np.array(VT)[np.array(FT, dtype=np.int64)]
    return np.array(V), F, UV, L


def signed_areas(UV):
    a, b, c = UV[:, 0], UV[:, 1], UV[:, 2]
    return 0.5 * ((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]))


def rot(p, j):
    for _ in range(j % 4):
        p = np.array([-p[1], p[0]])
    return p


def is_int(x):
    return bool(np.all(np.abs(np.asarray(x) - np.round(x)) <= TOL))


def map_checks(F, UV, features):
    """Integer seamless (line 4) and features on whole-number lines."""
    he = {}
    for i, t in enumerate(F):
        for k in range(3):
            he[(int(t[k]), int(t[(k + 1) % 3]))] = (i, k)
    bad_edges = 0
    for (a, b), (i, k) in he.items():
        if a > b or (b, a) not in he:
            continue
        i2, k2 = he[(b, a)]
        p0, p1 = UV[i, k], UV[i, (k + 1) % 3]          # a, b in face i
        q0, q1 = UV[i2, k2], UV[i2, (k2 + 1) % 3]      # b, a in face i2
        best = min(range(4), key=lambda j: np.sum(((p1 - p0) + rot(q1 - q0, j)) ** 2))
        t1, t2 = p0 - rot(q1, best), p1 - rot(q0, best)
        if not (np.allclose(t1, t2, atol=TOL) and is_int(t1)):
            bad_edges += 1
    # vertices whose corner angles do not sum to 2 pi (in quarter turns) must sit on whole numbers
    angle = np.zeros(int(F.max()) + 1)
    corner_uv = {}
    for i, t in enumerate(F):
        for k in range(3):
            a, b, c = UV[i, k], UV[i, (k + 1) % 3], UV[i, (k + 2) % 3]
            u, w = b - a, c - a
            cosv = np.dot(u, w) / max(np.linalg.norm(u) * np.linalg.norm(w), 1e-300)
            angle[t[k]] += math.acos(max(-1.0, min(1.0, cosv)))
            corner_uv.setdefault(int(t[k]), []).append(a)
    quarter = np.round(angle / (math.pi / 2)).astype(int)
    singular = [v for v in corner_uv if quarter[v] != 4]
    singular_off = sum(1 for v in singular if not is_int(np.array(corner_uv[v])))
    held = 0
    for a, b in features:
        if (a, b) in he:
            i, k = he[(a, b)]
        elif (b, a) in he:
            i, k = he[(b, a)]
        else:
            continue
        p0, p1 = UV[i, k], UV[i, (k + 1) % 3]
        if any(abs(p0[d] - p1[d]) <= TOL and is_int([p0[d], p1[d]]) for d in (0, 1)):
            held += 1
    return {"seamless_bad_edges": bad_edges, "singular_vertices": len(singular),
            "singular_off_integer": singular_off, "features_held": held}


def non_manifold_edges(F):
    he = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    _, counts = np.unique(np.sort(he, 1), axis=0, return_counts=True)
    return int((counts > 2).sum())


def measure_quads(path):
    V, faces = metrics.read_obj(path)
    if len(faces) == 0:
        return {"qex_faces": 0}
    sizes = np.array([len(f) for f in faces], dtype=np.int64)
    he = np.array([(f[k], f[(k + 1) % len(f)]) for f in faces for k in range(len(f))], dtype=np.int64)
    he = he[he[:, 0] != he[:, 1]]
    key = he.min(1) * len(V) + he.max(1)
    _, counts = np.unique(key, return_counts=True)
    return {"qex_faces": len(faces), "qex_non_quads": int((sizes != 4).sum()),
            "qex_folded": metrics.folded_faces(V, faces, sizes),
            "qex_non_manifold_edges": int((counts > 2).sum())}


def run_qex(qex, V, F, UV, txt, obj):
    with open(txt, "w") as f:
        f.write(f"V {len(V)}\n")
        for p in V:
            f.write("%r %r %r\n" % tuple(float(x) for x in p))
        f.write(f"T {len(F)}\n")
        for t, uv in zip(F, UV):
            f.write(" ".join(str(int(x)) for x in t) + " " + " ".join(repr(float(x)) for x in uv.reshape(-1)) + "\n")
    if os.path.exists(obj):
        os.remove(obj)
    p = subprocess.run([qex, txt, obj], capture_output=True, text=True, timeout=TIMEOUT_S)
    if p.returncode != 0 or not os.path.exists(obj):
        return {"qex_status": "failed", "qex_returncode": p.returncode}
    return {"qex_status": "ended", **measure_quads(obj)}


def run(cli, quantizer, qex, work, out):
    mesh_dir = os.path.join(work, "meshes")
    os.makedirs(mesh_dir, exist_ok=True)
    done = set()
    if os.path.exists(out):
        with open(out) as f:
            done = {(r["mesh"], r["target"]) for r in map(json.loads, f)}
    for name, make in make_synthetic.closed_set().items():
        V0, F0 = make()
        path = make_synthetic.write_obj(os.path.join(mesh_dir, name + ".obj"), V0, F0)
        for T in targets():
            if (name, T) in done:
                continue
            d = os.path.join(work, "runs", f"{name}_t{T}")
            os.makedirs(d, exist_ok=True)
            for old in glob.glob(os.path.join(d, "*")):
                os.remove(old)
            row = {"mesh": name, "target": T, "input_sha256": make_synthetic.sha256(path)}
            env = dict(os.environ, AUTOREMESHER_COVER_DUMP=os.path.join(d, "cover"))
            t0 = time.monotonic()
            p = subprocess.run([cli, "--input", path, "--output", os.path.join(d, "ours.obj"), "--target-quads",
                                str(T), *FLAGS], capture_output=True, text=True, env=env, timeout=3600)
            row["ours_wall_s"] = round(time.monotonic() - t0, 3)
            row["ours_returncode"] = p.returncode
            stages = sorted(glob.glob(os.path.join(d, "cover.*.continuous")),
                            key=lambda s: int(s.split(".")[-2]))
            if not stages:
                row["status"] = "no map"
                emit(row, out)
                continue
            row["solves"] = len(stages)
            V, F, UV, K = read_cover(stages[-1])
            seamless = os.path.join(d, "seamless.obj")
            row["features_given"] = write_seamless_obj(seamless, V, F, UV, K)
            area = signed_areas(UV)
            row.update(input_triangles=len(F), input_flipped=int((area <= 0).sum()),
                       input_map_area=float(area.sum()))
            qout = os.path.join(d, "quantized.obj")
            t0 = time.monotonic()
            try:
                p = subprocess.run([quantizer, "-s", "1", "-r", "-o", qout, seamless], capture_output=True,
                                   text=True, timeout=TIMEOUT_S)
                row["seconds"] = round(time.monotonic() - t0, 3)
                text = p.stdout + p.stderr
                if p.returncode < 0:
                    row.update(status="crashed", signal=-p.returncode, output_tail=text.splitlines()[-10:])
                elif "The input is not valid" in text:
                    row.update(status="refused", error=[l for l in text.splitlines() if "[ERROR]" in l][:1])
                elif p.returncode != 0 or not os.path.exists(qout):
                    row.update(status="failed", returncode=p.returncode, output_tail=text.splitlines()[-10:])
                else:
                    row["status"] = "ended"
                    Vq, Fq, UVq, L = read_map_obj(qout)
                    aq = signed_areas(UVq)
                    row.update(output_triangles=len(Fq), output_flipped=int((aq <= 0).sum()),
                               output_map_area=float(aq.sum()), non_manifold_edges=non_manifold_edges(Fq),
                               output_feature_edges=len(L), **map_checks(Fq, UVq, L))
                    row.update(run_qex(qex, Vq, Fq, UVq, os.path.join(d, "qex_in.txt"),
                                       os.path.join(d, "qex_quads.obj")))
            except subprocess.TimeoutExpired:
                row.update(status="timeout", seconds=round(time.monotonic() - t0, 3))
            emit(row, out)


def emit(row, out):
    print(json.dumps(row), flush=True)
    with open(out, "a") as f:
        f.write(json.dumps(row) + "\n")


def summary(out):
    with open(out) as f:
        rows = [json.loads(l) for l in f]
    print("| mesh | target | status | map triangles | flipped in | map area out | flipped out | non-manifold "
          "edges | seamless bad edges | singular off grid | features held | quantizer s | our quads (libQEx) "
          "| non-quads | folded |")
    print("|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in rows:
        g = r.get
        feats = f"{g('features_held')} / {g('features_given')}" if r["status"] == "ended" else ""
        cells = [r["mesh"], r["target"], r["status"], g("input_triangles", ""), g("input_flipped", ""),
                 f"{g('output_map_area'):.1f}" if "output_map_area" in r else "", g("output_flipped", ""),
                 g("non_manifold_edges", ""), g("seamless_bad_edges", ""),
                 f"{g('singular_off_integer')} / {g('singular_vertices')}" if "singular_vertices" in r else "",
                 feats, g("seconds", ""), g("qex_faces", g("qex_status", "")), g("qex_non_quads", ""),
                 g("qex_folded", "")]
        print("| " + " | ".join(str(c) for c in cells) + " |")
    print()
    for s in ("ended", "refused", "failed", "crashed", "timeout", "no map"):
        print(f"- {s}: {sum(r['status'] == s for r in rows)} of {len(rows)}")


if __name__ == "__main__":
    if len(sys.argv) == 7 and sys.argv[1] == "run":
        run(*sys.argv[2:7])
    elif len(sys.argv) == 3 and sys.argv[1] == "summary":
        summary(sys.argv[2])
    else:
        sys.exit(__doc__)
