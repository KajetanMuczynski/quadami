# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""metriko-baseline: metriko_probe (cones of metriko's field) on the closed set, plus one torus tessellated
another way, which is also run through the whole of metriko at target 500 (second route for the torus crash).

    python3 tools/bench/metriko/probe_closed.py METRIKO_PROBE WORK_DIR [METRIKO_RUN]

With METRIKO_RUN, also runs the whole of metriko on the other torus and measures its output (run_closed.measure).
"""
import json
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import make_synthetic  # noqa: E402
import run_closed  # noqa: E402


def other_torus(R=1.0, r=0.35, nu=40, nv=17):
    """Torus on a coarse nu x nv grid, diagonals alternating per cell (not make_synthetic's tessellation)."""
    u = np.arange(nu) * 2 * np.pi / nu
    v = np.arange(nv) * 2 * np.pi / nv
    U, W = np.meshgrid(u, v, indexing="ij")
    V = np.stack([(R + r * np.cos(W)) * np.cos(U), (R + r * np.cos(W)) * np.sin(U), r * np.sin(W)], -1).reshape(-1, 3)
    idx = lambda i, j: (i % nu) * nv + (j % nv)
    F = []
    for i in range(nu):
        for j in range(nv):
            a, b, c, d = idx(i, j), idx(i + 1, j), idx(i + 1, j + 1), idx(i, j + 1)
            F += [[a, b, c], [a, c, d]] if (i + j) % 2 == 0 else [[a, b, d], [b, c, d]]
    return V, np.array(F, dtype=np.int64)


def main(probe, work, full=None):
    os.makedirs(os.path.join(work, "meshes"), exist_ok=True)
    jobs = dict(make_synthetic.closed_set())
    jobs["other_torus_40x17"] = other_torus
    for name, make in jobs.items():
        V, F = make()
        path = make_synthetic.write_obj(os.path.join(work, "meshes", name + ".obj"), V, F)
        A, D = run_closed.area_and_diag(V, F)
        scale = (A / 500) ** 0.5 / D
        p = subprocess.run([probe, path], capture_output=True, text=True, timeout=900)
        row = {"mesh": name, "target": 500, "returncode": p.returncode, "stdout": p.stdout.strip()}
        if full and name == "other_torus_40x17":
            q = os.path.join(work, name + "_quads.obj")
            f = subprocess.run([full, path, repr(scale), q], capture_output=True, text=True, timeout=900)
            row["full_returncode"] = f.returncode
            row["full_stdout"] = f.stdout.strip()
            if f.returncode == 0:
                row["full_measure"] = run_closed.measure(q)
        print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:4])
