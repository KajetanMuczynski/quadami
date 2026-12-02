# SPDX-License-Identifier: GPL-3.0-or-later
"""Is the reviewer's sliding-border end state still one integer-grid map? The end coordinates go back into the cells and
through the reviewer's check of claim B (same lengths across arcs, whole-number shifts, angles, areas)."""
import sys, json, os, subprocess, collections
import numpy as np
import gridcheck as G
E, C = G.E, G.C
sys.argv=[sys.argv[0]]+sys.argv[1:]
import importlib
src=open('/tmp/disprove_d/d_floor.py').read()
i=src.index("for name,index,record in E.records(run,'axe'):")
ns={}
exec(compile(src[:i].replace("out=open('/tmp/disprove_d/d_floor.jsonl','a')","").replace("only=sys.argv[1] if len(sys.argv)>1 else ''",""),'d_floor_head','exec'),ns)
write_slide=ns['write_slide']; drive=ns['drive']; prob=ns['prob']; xout=ns['xout']
run='/home/claude/ar-work/runs/7d1b6062a7c5+e9f4d5ca'
for name,index,record in E.records(run,'axe'):
    if not any(k in name for k in sys.argv[1:]): continue
    g=E.parse(record['tgeom']); dump=json.loads(record['tq_dump'])
    mesh=E.Split(g).build(); s=E.snap(mesh)
    for arm,tris,parent,tuv,arc_of,nv in (('split',mesh.tris,mesh.parent,mesh.tuv,mesh.arc_of,mesh.node_vertex),('snap',s[0],s[1],E.snap.tuv,s[2],s[3])):
        maps=C.CellMaps(g,mesh.pos,tris,tuv,arc_of,nv,dump,5).run()
        badA,numA,emb=G.check_embedding(g,mesh.pos,tris,parent,arc_of,nv,[])
        stats,nslide=write_slide(maps,arc_of,nv,dump,prob)
        st,rv,x1=drive(3,"1e-3")
        # read the file back: per triangle corner the coordinates at the end; put them into the cells' uv by class
        with open(prob) as f:
            f.readline(); f.readline(); ntri=int(f.readline()); rows=np.array(f.read().split(),dtype=float).reshape(ntri,19)
        cur=ns['current2'](rows,x1)
        n=0; clash=0.0
        for cell,uv,local,reference,vertex_of,place3,fixed,on_side in maps.out:
            new={}
            for t in local:
                for k,c in enumerate(t):
                    p=(float(cur[n,k,0]),float(cur[n,k,1]))
                    if c in new: clash=max(clash,abs(new[c][0]-p[0]),abs(new[c][1]-p[1]))
                    new[c]=p
                n+=1
            moved=max(max(abs(new[c][0]-uv[c][0]),abs(new[c][1]-uv[c][1])) for c in uv)
            uv.clear(); uv.update(new)
        notes=[]
        bad,num=G.check_maps(g,dump,record,mesh.pos,tris,arc_of,nv,maps,emb,notes)
        print(name,index,arm,'slide end %.2f from %.2f, unknowns %d'%(st['energy_end'],st['energy_start'],nslide),'| class given two places:',clash,'| claim-B check on the end state:',dict(bad),{k:float('%.3g'%v) for k,v in num['worst'].items() if 'passed' not in k},notes[:2],flush=True)
