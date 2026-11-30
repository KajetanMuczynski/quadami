#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Colours of the irregular vertices of quad meshes (research, TODO 5.7).

    quad_colours.py OUT.obj [...]

Two-colours every connected part along its edges (a quad mesh from an integer grid map with even
translations is bipartite, the colour is the parity of u + v) and counts the interior valence 3 and
valence 5 vertices per colour. Parts with non-quads, parts that are not bipartite and parts with
fewer than 4 such vertices are counted apart (docs/sessions/2026-11-30-cover-lattice-parity.md).
"""
import collections
import sys
def check(path):
    V=0; faces=[]
    for line in open(path):
        if line.startswith('v '): V+=1
        elif line.startswith('f '):
            faces.append([int(t.split('/')[0])-1 for t in line.split()[1:]])
    nonquad=sum(len(f)!=4 for f in faces)
    adj=collections.defaultdict(set); ecount=collections.Counter()
    for f in faces:
        for i in range(len(f)):
            a,b=f[i],f[(i+1)%len(f)]
            adj[a].add(b); adj[b].add(a); ecount[(min(a,b),max(a,b))]+=1
    boundary=set()
    for (a,b),n in ecount.items():
        if n!=2: boundary.add(a); boundary.add(b)
    colour={}; res=[]
    for s in adj:
        if s in colour: continue
        colour[s]=0; comp=[s]; stack=[s]; bip=True
        while stack:
            x=stack.pop()
            for y in adj[x]:
                if y not in colour: colour[y]=1-colour[x]; comp.append(y); stack.append(y)
                elif colour[y]==colour[x]: bip=False
        c=[0,0]; other=[0,0]
        for x in comp:
            if x in boundary: continue
            d=len(adj[x])
            if d in (3,5): c[colour[x]]+=1
            elif d!=4: other[colour[x]]+=1
        res.append((len(comp),bip,c,other))
    return nonquad,res
tot=collections.Counter(); rows=[]
for path in sorted(sys.argv[1:]):
    nonquad,res=check(path)
    for n,bip,c,other in res:
        if n<30 or sum(c)<4: tot['parts skipped (tiny or <4 irregular)']+=1; continue
        if nonquad: tot['parts in meshes with non-quads']+=1; continue
        if not bip: tot['parts not bipartite']+=1; continue
        tot['parts tested']+=1
        minority=min(c)
        tot['one colour']+= minority==0
        tot['irregular 3/5 vertices']+=sum(c); tot['of them in minority colour']+=minority
        tot['valence 2/6+ vertices']+=sum(other)
        rows.append((minority/sum(c),path.split('/runs/')[-1],c,other))
for k,v in tot.items(): print(f"{k}: {v}")
rows.sort(reverse=True)
for r in rows[:8]: print(" worst:",round(r[0],2),r[1],r[2],r[3])
