#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Runs of one set whose output's Euler characteristic differs between two ab.py arms (research, TODO 5.7).

    euler_diff.py RUN_DIR_A RUN_DIR_B SET

V - E + F of every out.obj, per run folder present in both arms. Prints how many runs were compared,
how many differ and which.
"""
import glob
import os
import sys


def euler(path):
    vertices = 0
    faces = 0
    edges = set()
    for line in open(path):
        if line.startswith("v "):
            vertices += 1
        elif line.startswith("f "):
            face = [int(t.split("/")[0]) for t in line.split()[1:]]
            faces += 1
            for i in range(len(face)):
                a, b = face[i], face[(i + 1) % len(face)]
                edges.add((min(a, b), max(a, b)))
    return vertices - len(edges) + faces


def main():
    a_dir, b_dir, set_name = sys.argv[1].rstrip("/"), sys.argv[2].rstrip("/"), sys.argv[3]
    compared = 0
    differ = []
    missing = 0
    for folder in sorted(glob.glob(f"{a_dir}/{set_name}/*/*/u*")):
        relative = folder[len(a_dir) + 1 :]
        a, b = folder + "/out.obj", f"{b_dir}/{relative}/out.obj"
        if not (os.path.exists(a) and os.path.exists(b)):
            missing += 1
            continue
        compared += 1
        ea, eb = euler(a), euler(b)
        if ea != eb:
            differ.append(f"{relative}: {ea} -> {eb}")
    print(f"{set_name}: compared {compared} missing {missing} differ {len(differ)}")
    for line in differ[:12]:
        print("  ", line)


if __name__ == "__main__":
    main()
