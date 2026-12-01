#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""How much of the input's marked lines an output's edges run along (research, TODO 5.7).

    line_coverage.py INPUT.obj SET NAME=RUN_DIR [NAME=RUN_DIR ...]

INPUT.obj carries the marked lines as `l` elements. Each line is sampled every quarter of a quad edge
(sqrt(input area / the run's target)); a sample counts when an output edge passes within a tenth of a
quad edge of it at under about 20 degrees to the line. Prints the share over all runs of the arm and
the per-run minimum, median and maximum. Measured on out.obj alone, so it does not depend on what
the solver reports as kept or dropped.
"""
import sys, glob, math, json, numpy as np
from scipy.spatial import cKDTree
def load(path):
    V=[];F=[];L=[]
    for line in open(path):
        p=line.split()
        if not p: continue
        if p[0]=='v': V.append([float(x) for x in p[1:4]])
        elif p[0]=='f': F.append([int(t.split('/')[0])-1 for t in p[1:]])
        elif p[0]=='l': L.append((int(p[1])-1,int(p[2])-1))
    return np.array(V),F,L
def coverage(inp,out,quads):
    V,F,L=inp
    OV,OF,_=out
    tri=[f for f in F if len(f)==3]
    area=sum(0.5*np.linalg.norm(np.cross(V[b]-V[a],V[c]-V[a])) for a,b,c in tri); h=math.sqrt(area/quads)
    E=set()
    for f in OF:
        for i in range(len(f)):
            a,b=f[i],f[(i+1)%len(f)]; E.add((min(a,b),max(a,b)))
    E=np.array(sorted(E)); A=OV[E[:,0]]; B=OV[E[:,1]]; mid=(A+B)/2; d=B-A; ln=np.linalg.norm(d,axis=1); d=d/np.maximum(ln,1e-30)[:,None]
    tree=cKDTree(mid); R=max(ln.max(),h)
    hit=tot=0
    for a,b in L:
        p,q=V[a],V[b]; seg=q-p; sl=np.linalg.norm(seg)
        if sl<1e-12: continue
        dirn=seg/sl; n=max(1,int(sl/(0.25*h)))
        for k in range(n):
            s=p+seg*((k+0.5)/n); tot+=1
            for e in tree.query_ball_point(s,R):
                if abs(float(np.dot(d[e],dirn)))<0.94: continue
                t=np.clip(np.dot(s-A[e],d[e]),0,ln[e]); 
                if np.linalg.norm(A[e]+d[e]*t-s)<0.1*h: hit+=1; break
    return hit,tot
inp=load(sys.argv[1]); setname=sys.argv[2]
for arm in sys.argv[3:]:
    name,path=arm.split('=')
    hit=tot=0; per=[]
    for d in sorted(glob.glob(f'{path}/{setname}/*/*/u*')):
        q=json.load(open(d+'/report.json'))['output']['quads']
        tq=int(d.split('-t')[-1].split('/')[0])
        a,b=coverage(inp,load(d+'/out.obj'),tq); hit+=a; tot+=b; per.append(a/b)
    print(f"{name}: marked-line samples with an output edge along them: {100*hit/tot:.0f} % | per run min {100*min(per):.0f} median {100*np.median(per):.0f} max {100*max(per):.0f}")
