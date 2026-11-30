#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Where the cones of a rounded cover sit on the integer grid (research, TODO 5.7).

    cone_parity.py DUMP.rounded [...]

Reads a map written by `--experiment cover_dump=<prefix>` ("v x y z", "f a b c u v u v u v k k k").
The rotation between two faces is read from the shared edge's two uv images, a vertex is a cone when
the rotations around it do not sum to 0 mod 4. Prints, per rotation sum, how many cone corners have
integer (u, v) and whether u + v is even or odd. With every seam translation in (2Z)^2 a quarter-turn
cone is the fixed point of x -> R x + T, T even, so u + v must be even
(docs/sessions/2026-11-30-cover-lattice-parity.md).
"""
import sys

import numpy as np
from collections import defaultdict
path = sys.argv[1]
V=[]; F=[]; UV=[]
for line in open(path):
    p=line.split()
    if not p: continue
    if p[0]=='v': V.append([float(x) for x in p[1:4]])
    elif p[0]=='f':
        F.append([int(x) for x in p[1:4]]); UV.append([float(x) for x in p[4:10]])
F=np.array(F); UV=np.array(UV).reshape(-1,3,2)
base = F.min()
he={}
for f,(a,b,c) in enumerate(F):
    for i in range(3):
        he[(F[f,i],F[f,(i+1)%3])]=(f,i)
def rot(d,r):
    for _ in range(r): d=np.array([-d[1],d[0]])
    return d
corners=defaultdict(list)
for f in range(len(F)):
    for i in range(3): corners[F[f,i]].append((f,i))
cone=[];regular=[];undetermined=0;boundary=0
for v,cs in corners.items():
    total=0; ok=True
    for f,i in cs:
        n=F[f,(i+1)%3]
        g=he.get((n,v))
        if g is None: ok=False; boundary+=1; break
        gf,gi=g
        df=UV[f,(i+1)%3]-UV[f,i]
        dg=UV[gf,gi]-UV[gf,(gi+1)%3]   # g holds n->v; v is at gi+1, n at gi: vector v->n
        if np.abs(df).max()<1e-9 or np.abs(dg).max()<1e-9: ok=None; break
        best=None
        for r in range(4):
            if np.abs(rot(dg,r)-df).max()<1e-6: best=r
        if best is None: ok=None; break
        total+=best
    if ok is None: undetermined+=1; continue
    if not ok: continue
    (cone if total%4 else regular).append((v,total%4))
def stats(lst,name):
    nonint=0; odd=0; even=0; n=0
    for v,idx in lst:
        for f,i in corners[v]:
            u,w=UV[f,i]; n+=1
            if abs(u-round(u))>1e-6 or abs(w-round(w))>1e-6: nonint+=1; continue
            if (round(u)+round(w))%2: odd+=1
            else: even+=1
    print(f"{name}: vertices {len(lst)} corners {n} non-integer {nonint} integer-even {even} integer-odd {odd}")
print(path.split('/')[-1], "faces",len(F),"boundary-vertices",boundary,"undetermined",undetermined)
from collections import Counter
print(" cone rotation sums:",dict(Counter(i for _,i in cone)))
stats(cone,"  cones"); stats(regular,"  regular")
for k in (1,2,3):
    stats([c for c in cone if c[1]==k], f"  cones with rotation sum {k}")
# per-vertex: do all corners of one cone agree in parity?
mixed=0
for v,idx in cone:
    ps={int(round(UV[f,i][0])+round(UV[f,i][1]))%2 for f,i in corners[v]}
    mixed+= len(ps)>1
print("  cone vertices whose corners disagree in parity:",mixed)
