# SPDX-License-Identifier: GPL-3.0-or-later
"""Holes in the author's check(): faults it passes. One blade solve."""
import json, copy
import gridcheck as G
E=G.E
run='/home/claude/ar-work/runs/7d1b6062a7c5+e9f4d5ca'
name,index,record=next(iter(E.records(run,'axe')))
g=E.parse(record['tgeom']); mesh=E.Split(g).build(); s=E.snap(mesh)
for arm,tris,parent,arc_of,nv in (('split',mesh.tris,mesh.parent,mesh.arc_of,mesh.node_vertex),('snap',s[0],s[1],s[2],s[3])):
    print(arm,'clean: author',dict(E.check(g,mesh.pos,tris,arc_of,nv)[0]),'reviewer',dict(G.check_embedding(g,mesh.pos,tris,parent,arc_of,nv,[])[0]))
    t2=list(tris); a,b,c=t2[7]; t2[7]=(a,c,b)
    print('  one triangle turned over: author',dict(E.check(g,mesh.pos,t2,arc_of,nv)[0]),'| reviewer',list(G.check_embedding(g,mesh.pos,t2,parent,arc_of,nv,[])[0])[:3])
    # an inserted or original inner vertex moved inside its fan so that a triangle folds over but the area sum stays within 1e-9? move far: area changes
    g2=copy.deepcopy(g); big=max(range(len(g2['cells'])),key=lambda i:len(g2['cells'][i])); st=g2['cells'][big]; st[0],st[2]=st[2],st[0]
    print('  tracer cell with its border arcs in another order: author',dict(E.check(g2,mesh.pos,tris,arc_of,nv)[0]),'| reviewer',list(G.check_embedding(g2,mesh.pos,tris,parent,arc_of,nv,[])[0])[:2])
    # all triangles turned over (mirror surface)
    t3=[(a,c,b) for a,b,c in tris]
    print('  every triangle turned over: author',dict(E.check(g,mesh.pos,t3,arc_of,nv)[0]),'| reviewer',list(G.check_embedding(g,mesh.pos,t3,parent,arc_of,nv,[])[0])[:3])
    # naive (uncompensated) area sums, to see that the reviewer's zero area shift is not an artefact
    import math
    def naive(P,T):
        s=0.0
        for a,b,c in T: s=s+0.5*G.len3(G.cross3(G.sub3(P[b],P[a]),G.sub3(P[c],P[a])))
        return s
    n1,n0=naive(mesh.pos,tris),naive(g['pos'],g['faces'])
    print('  area, plain running sums: embedded',repr(n1),'original',repr(n0),'relative difference',abs(n1-n0)/n0)
