#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Which cones of a cover collapse (research, TODO 5.7).

    cone_collapse.py QUADS DUMP.continuous [...]

Reads a map written by `--experiment cover_dump=<prefix>`. A quarter-turn cone is ordinary when the
map's angle around it is 1.5 or 2.5 pi and collapsed when it is one turn short (-0.5 or 0.5 pi); the
class is read from the angle itself, not from a rotation convention. Prints the collapsed cones'
distance to the nearest cone in quad edges (sqrt(area / QUADS)) against the open ones', their share
on constrained edges, the split by cone type, the half-turn cones' angles and the wrongly wound
regular vertices (docs/sessions/2026-12-01-fold-free-map-reading.md).
"""
import collections
import math
import sys
from collections import defaultdict

import numpy as np

def rot(d,r):
    for _ in range(r): d=np.array([-d[1],d[0]])
    return d
def sang(a,b): return math.atan2(a[0]*b[1]-a[1]*b[0], a[0]*b[0]+a[1]*b[1])
def analyse(path,quads):
    V=[];F=[];UV=[];K=[]
    for line in open(path):
        p=line.split()
        if not p: continue
        if p[0]=='v': V.append([float(x) for x in p[1:4]])
        elif p[0]=='f':
            F.append([int(x) for x in p[1:4]]); UV.append([float(x) for x in p[4:10]]); K.append([int(float(x)) for x in p[10:13]])
    V=np.array(V); F=np.array(F); UV=np.array(UV).reshape(-1,3,2); K=np.array(K); base=F.min(); F=F-base
    area=0.5*np.linalg.norm(np.cross(V[F[:,1]]-V[F[:,0]],V[F[:,2]]-V[F[:,0]]),axis=1); h=math.sqrt(area.sum()/quads)
    he={}
    for f in range(len(F)):
        for i in range(3): he[(F[f,i],F[f,(i+1)%3])]=(f,i)
    corners=defaultdict(list)
    for f in range(len(F)):
        for i in range(3): corners[F[f,i]].append((f,i))
    flipped=np.array([ (UV[f,1,0]-UV[f,0,0])*(UV[f,2,1]-UV[f,0,1])-(UV[f,1,1]-UV[f,0,1])*(UV[f,2,0]-UV[f,0,0])<0 for f in range(len(F))])
    info={}
    for v,cs in corners.items():
        R=0; ang=0.0; ok=True; cons=False; fl=False
        for f,i in cs:
            n=F[f,(i+1)%3]; g=he.get((n,v))
            if g is None: ok=False; break
            gf,gi=g
            out=UV[f,(i+1)%3]-UV[f,i]; inn=UV[f,(i+2)%3]-UV[f,i]
            dg=UV[gf,gi]-UV[gf,(gi+1)%3]
            if np.abs(out).max()<1e-12 or np.abs(inn).max()<1e-12 or np.abs(dg).max()<1e-12: ok=None; break
            best=min(range(4),key=lambda r: np.abs(rot(dg,r)/np.linalg.norm(dg)-out/np.linalg.norm(out)).max())
            R+=best; ang+=sang(out,inn); cons=cons or K[f,i]!=0 or K[f,(i+2)%3]!=0; fl=fl or flipped[f]
        if ok is not True: continue
        info[v]=(R%4, ang, cons, fl, len(cs))
    cones=[v for v,x in info.items() if x[0]!=0]
    P=V[cones]
    def nearest(v):
        d=np.linalg.norm(P-V[v],axis=1); d=d[d>1e-12]; return d.min()/h
    rows=[]
    for v in cones:
        R,ang,cons,fl,val=info[v]
        a=ang/math.pi
        # classify by the angle itself: 1.5 or 2.5 pi is an ordinary cone, -0.5 or 0.5 pi is one turn short
        turns=None if R==2 else (0 if min(abs(a-1.5),abs(a-2.5))<0.25 else (-1 if min(abs(a+0.5),abs(a-0.5))<0.25 else (-2 if a<-0.75 else 1)))
        rows.append((R,turns,ang,nearest(v),cons,fl,val))
    q=[r for r in rows if r[0] in (1,3)]
    col=[r for r in q if r[1]!=0]; opn=[r for r in q if r[1]==0]
    med=lambda xs: float(np.median(xs)) if len(xs) else float('nan')
    print(path.split('/')[-1],'h %.3f'%h,'| quarter-cone angles in pi:',dict(sorted(collections.Counter(round(r[2]/math.pi,1) for r in rows if r[0] in (1,3)).items())),'| quarter-turn cones',len(q),'collapsed',len(col),'(turn counts',sorted(set(r[1] for r in col)),')')
    print('   nearest-cone distance in quad edges: collapsed median %.2f (quartiles %.2f-%.2f) | open median %.2f (%.2f-%.2f)'%(med([r[3] for r in col]),*np.percentile([r[3] for r in col],[25,75]),med([r[3] for r in opn]),*np.percentile([r[3] for r in opn],[25,75])))
    for lim in (1.0,1.5,2.0,3.0):
        a=[r for r in q if r[3]<lim]; print('   cones with a neighbour within %.1f edges: %d, collapsed %d (%.0f %%)'%(lim,len(a),sum(r[1]!=0 for r in a),100*sum(r[1]!=0 for r in a)/max(1,len(a))))
    far=[r for r in q if r[3]>=3.0]; print('   cones with no neighbour within 3 edges: %d, collapsed %d'%(len(far),sum(r[1]!=0 for r in far)))
    print('   on a constrained edge: collapsed %d of %d | open %d of %d'%(sum(r[4] for r in col),len(col),sum(r[4] for r in opn),len(opn)))
    print('   by index: valence-3 type (R=1) collapsed %d of %d | valence-5 type (R=3) collapsed %d of %d'%(sum(r[1]!=0 for r in q if r[0]==1),sum(r[0]==1 for r in q),sum(r[1]!=0 for r in q if r[0]==3),sum(r[0]==3 for r in q)))
    print('   triangles around the cone vertex: collapsed median %.0f (min %d) | open median %.0f (min %d)'%(med([r[6] for r in col]),min(r[6] for r in col),med([r[6] for r in opn]),min(r[6] for r in opn)))
    print('   by missing turns:',{t:sum(r[1]==t for r in col) for t in sorted(set(r[1] for r in col))},'| collapsed cones with a flipped triangle in their fan: %d of %d; open cones with one: %d of %d'%(sum(r[5] for r in col),len(col),sum(r[5] for r in opn),len(opn)))
    ht=[r for r in rows if r[0]==2]; print('   half-turn cones',len(ht),'map angles (in pi):',sorted(round(r[2]/math.pi,1) for r in ht),'| nearest median %.2f'%med([r[3] for r in ht]))
    # wrongly wound regular vertices
    coneset=set(cones); nearcone=set()
    for v in cones:
        for f,i in corners[v]:
            for w in F[f]: nearcone.add(w)
    reg=[(v,x) for v,x in info.items() if x[0]==0]
    mis=[(v,x) for v,x in reg if round(x[1]/(2*math.pi))!=1]
    print('   regular vertices',len(reg),'wrongly wound',len(mis),'| within one ring of a cone',sum(v in nearcone for v,_ in mis),'| on a constrained edge',sum(x[2] for _,x in mis),'| either',sum((v in nearcone) or x[2] for v,x in mis))
    print('   flipped triangles',int(flipped.sum()))
for p in sys.argv[2:]:
    analyse(p, int(sys.argv[1]))
