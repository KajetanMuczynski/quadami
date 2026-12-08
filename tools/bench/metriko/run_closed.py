# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""metriko-baseline probe (docs/research/tracks/metriko-baseline.md, lane P): metriko on set `closed`.

    python3 tools/bench/metriko/run_closed.py run METRIKO_RUN WORK_DIR OUT.jsonl [--no-refine]   # resumable
    python3 tools/bench/metriko/run_closed.py summary OUT.jsonl                    # markdown table

run: writes the 13 `closed` meshes (make_synthetic.closed_set) to WORK_DIR/meshes, then for every mesh and
target (corpus.json defaults) runs METRIKO_RUN (tools/bench/metriko/metriko_run.cpp) at
scale = sqrt(A / T) / D (line metriko-baseline-2), with a 900 s wall-clock limit, and measures the written
OBJ (line metriko-baseline-3). Rows already in OUT.jsonl are skipped.
"""
import json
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


def targets():
    with open(os.path.join(os.path.dirname(HERE), "corpus.json")) as f:
        return json.load(f)["sets"]["closed"]["targets"]


def area_and_diag(V, F):
    F = np.asarray(F, dtype=np.int64)
    a = 0.5 * np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1).sum()
    return float(a), float(np.linalg.norm(V.max(0) - V.min(0)))


def measure(path):
    V, faces = metrics.read_obj(path)
    sizes = np.array([len(f) for f in faces], dtype=np.int64)
    he = np.array([(f[k], f[(k + 1) % len(f)]) for f in faces for k in range(len(f))], dtype=np.int64)
    he = he[he[:, 0] != he[:, 1]]
    key = he.min(1) * len(V) + he.max(1)
    _, counts = np.unique(key, return_counts=True)
    # degenerate as in metrics.folded_mask: repeated corner, or area <= 1e-12 x longest edge squared
    fid, v, nx, _ = metrics.corners(faces)
    N = np.zeros((len(faces), 3))
    np.add.at(N, fid, np.cross(V[v], V[nx]))
    e1 = V[nx] - V[v]
    longest = np.zeros(len(faces))
    np.maximum.at(longest, fid, np.sum(e1 * e1, 1))
    repeated = np.array([len(set(f)) != len(f) for f in faces], dtype=bool)
    degenerate = repeated | (0.5 * np.linalg.norm(N, axis=1) <= 1e-12 * longest)
    return {"faces": len(faces), "non_quads": int((sizes != 4).sum()),
            "folded": metrics.folded_faces(V, faces, sizes),
            "degenerate": int(degenerate.sum()), "non_manifold_edges": int((counts > 2).sum()),
            "boundary_edges": int((counts == 1).sum())}


def run(binary, work, out, extra=()):
    mesh_dir = os.path.join(work, "meshes")
    quad_dir = os.path.join(work, "quads_norefine" if extra else "quads")
    os.makedirs(mesh_dir, exist_ok=True)
    os.makedirs(quad_dir, exist_ok=True)
    done = set()
    if os.path.exists(out):
        with open(out) as f:
            done = {(r["mesh"], r["target"]) for r in map(json.loads, f)}
    for name, make in make_synthetic.closed_set().items():
        V, F = make()
        path = make_synthetic.write_obj(os.path.join(mesh_dir, name + ".obj"), V, F)
        A, D = area_and_diag(V, F)
        for T in targets():
            if (name, T) in done:
                continue
            scale = (A / T) ** 0.5 / D
            qpath = os.path.join(quad_dir, f"{name}_t{T}.obj")
            if os.path.exists(qpath):
                os.remove(qpath)
            row = {"mesh": name, "target": T, "scale": scale, "input_sha256": make_synthetic.sha256(path),
                   "input_vertices": int(len(V)), "input_triangles": int(len(F))}
            t0 = time.monotonic()
            try:
                p = subprocess.run([binary, path, repr(scale), qpath, *extra], capture_output=True, text=True,
                                   timeout=TIMEOUT_S)
                row["wall_s"] = round(time.monotonic() - t0, 3)
                last = [l for l in p.stdout.splitlines() if l.startswith("{")]
                if p.returncode < 0:
                    row.update(status="crashed", signal=-p.returncode)
                elif last and p.returncode in (0, 1):
                    r = json.loads(last[-1])
                    row["seconds"] = r["seconds"]
                    if r["ok"]:
                        row.update(status="ended", quads_reported=r["quads"], **measure(qpath))
                    else:
                        row.update(status="threw", error=r["error"])
                else:
                    row.update(status="crashed", returncode=p.returncode)
                if row["status"] == "crashed":
                    row["output_tail"] = (p.stdout + p.stderr).splitlines()[-10:]
            except subprocess.TimeoutExpired:
                row.update(status="timeout", wall_s=round(time.monotonic() - t0, 3))
            print(json.dumps(row), flush=True)
            with open(out, "a") as f:
                f.write(json.dumps(row) + "\n")


def summary(out):
    with open(out) as f:
        rows = [json.loads(l) for l in f]
    print("| mesh | target | scale | status | quads | quads / target | non-quads | folded | degenerate "
          "| non-manifold edges | boundary edges | time s |")
    print("|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in rows:
        if r["status"] == "ended":
            print(f"| {r['mesh']} | {r['target']} | {r['scale']:.4f} | ended | {r['faces']} | "
                  f"{r['faces'] / r['target']:.2f} | {r['non_quads']} | {r['folded']} | {r['degenerate']} | "
                  f"{r['non_manifold_edges']} | {r['boundary_edges']} | {r['seconds']:.1f} |")
        else:
            t = r.get("seconds", r.get("wall_s"))
            print(f"| {r['mesh']} | {r['target']} | {r['scale']:.4f} | {r['status']} | | | | | | | | {t:.1f} |")
    print()
    for s in ("ended", "threw", "crashed", "timeout"):
        print(f"- {s}: {sum(r['status'] == s for r in rows)} of {len(rows)}")
    ended = [r for r in rows if r["status"] == "ended"]
    if ended:
        q = sum(r["faces"] for r in ended)
        print(f"- ended runs: {q} faces, {sum(r['folded'] for r in ended)} folded, "
              f"{sum(r['non_quads'] for r in ended)} non-quads, "
              f"{sum(r['non_manifold_edges'] for r in ended)} non-manifold edges, "
              f"{sum(r['boundary_edges'] for r in ended)} boundary edges")
    errs = {}
    for r in rows:
        if r["status"] == "threw":
            errs.setdefault(r["error"], []).append(f"{r['mesh']} t{r['target']}")
    for e, where in errs.items():
        print(f"- threw `{e}`: {', '.join(where)}")


if __name__ == "__main__":
    if len(sys.argv) in (5, 6) and sys.argv[1] == "run":
        run(sys.argv[2], sys.argv[3], sys.argv[4], tuple(sys.argv[5:]))
    elif len(sys.argv) == 3 and sys.argv[1] == "summary":
        summary(sys.argv[2])
    else:
        sys.exit(__doc__)
