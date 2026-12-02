# SPDX-License-Identifier: GPL-3.0-or-later
"""Claim D: what limits the energy drop of the P6 runs on the blade? Floors that no optimiser can pass with the cells' sizes
held (Jensen), the tiny eps, the stop rule, and an intervention: border vertices that are no quantizer nodes slide along their arcs."""
import sys, json, os, subprocess, collections, math
import numpy as np
import gridcheck as G
from cv_lib import energy, read_problem, current, exact_flips
E, C = G.E, G.C
run='/home/claude/ar-work/runs/7d1b6062a7c5+e9f4d5ca'
out=open('/tmp/disprove_d/d_floor.jsonl','a')
only=sys.argv[1] if len(sys.argv)>1 else ''
prob='/tmp/disprove_d/probd.txt'; xout='/tmp/disprove_d/xoutd.txt'

def write_slide(maps, arc_of, node_vertex, dump, path):
    """As the author's write_problem, but a border class whose vertex is no quantizer node and has two arc neighbours
    gets one unknown along its side, shared by all classes of that vertex."""
    nb=collections.defaultdict(set)
    for e in arc_of:
        a,b=tuple(e); nb[a].add(b); nb[b].add(a)
    qnode={v for n,v in node_vertex.items() if str(n) in dump['nodes']}
    variable, start, rows = {}, [], []
    slide_var={}; stats=collections.Counter()
    for cell, uv, local, reference, vertex_of, place3, fixed, on_side in maps.out:
        nxt={}
        for t in local:
            for k in range(3):
                c,c2=t[k],t[(k+1)%3]
                if c in fixed and c2 in fixed and vertex_of[c] is not None and vertex_of[c2] is not None and frozenset((vertex_of[c],vertex_of[c2])) in arc_of and (on_side[c]&on_side[c2]):
                    nxt.setdefault(c,[]).append(c2)
        def coord(c):
            """[(const, code)] for u and v of class c."""
            if c not in fixed:
                if (cell,c) not in variable:
                    variable[(cell,c)]=len(start); start.extend([uv[c][0],uv[c][1]])
                i=variable[(cell,c)]
                return [(0.0,i),(0.0,i+1)]
            v=vertex_of[c]
            if v is None or v in qnode or len(nb[v])!=2 or len(on_side[c])!=1 or len(nxt.get(c,()))!=1:
                stats['held']+=1
                return [(uv[c][0],-1),(uv[c][1],-1)]
            if v not in slide_var:
                slide_var[v]=len(start); start.append(0.0)
            i=slide_var[v]
            sigma = 1 if vertex_of[nxt[c][0]]==min(nb[v]) else -1
            (side,)=on_side[c]
            if side in (2,3): sigma=-sigma
            code = i if sigma>0 else -(i+2)
            stats['sliding']+=1
            return [(uv[c][0],code),(uv[c][1],-1)] if side in (0,2) else [(uv[c][0],-1),(uv[c][1],code)]
        for t, r in zip(local, reference):
            area = 0.5 * ((r[1][0] - r[0][0]) * (r[2][1] - r[0][1]) - (r[1][1] - r[0][1]) * (r[2][0] - r[0][0]))
            row = [x for p in r for x in p] + [area]
            for c in t:
                for const,code in coord(c): row += [const, code]
            rows.append(row)
    with open(path,'w') as f:
        f.write(f"{len(start)}\n"+" ".join(repr(x) for x in start)+f"\n{len(rows)}\n")
        for row in rows: f.write(" ".join(repr(x) for x in row)+"\n")
    return stats, len(slide_var)

def current2(rows, x):
    const=rows[:,7::2].reshape(-1,3,2); idx=rows[:,8::2].astype(int).reshape(-1,3,2)
    cur=const.copy(); m=idx>=0; cur[m]+=x[idx[m]]; m2=idx<=-2; cur[m2]-=x[-idx[m2]-2]
    return cur

def drive(rule, stop, env_extra=None):
    env=dict(os.environ); env.update(env_extra or {})
    done=subprocess.run(['/tmp/disprove_d/driver_inst',prob,str(rule),stop,xout],capture_output=True,text=True,env=env)
    lines=done.stdout.strip().split('\n'); st=json.loads(lines[0]); rv=json.loads(lines[1])
    return st, rv, np.loadtxt(xout,ndmin=1)

for name,index,record in E.records(run,'axe'):
    if only not in name: continue
    g=E.parse(record['tgeom']); dump=json.loads(record['tq_dump'])
    mesh=E.Split(g).build(); s=E.snap(mesh)
    arms=[('split',C.CellMaps(g,mesh.pos,mesh.tris,mesh.tuv,mesh.arc_of,mesh.node_vertex,dump,5).run(),mesh.arc_of,mesh.node_vertex),
          ('snap',C.CellMaps(g,mesh.pos,s[0],E.snap.tuv,s[2],s[3],dump,5).run(),s[2],s[3])]
    for arm,maps,arc_of,nv in arms:
        # floors
        W=0.0; A=0.0; floor_cell=0.0
        for cell,uv,local,reference,vertex_of,place3,fixed,on_side in maps.out:
            w=sum(0.5*((r[1][0]-r[0][0])*(r[2][1]-r[0][1])-(r[1][1]-r[0][1])*(r[2][0]-r[0][0])) for r in reference)
            a=sum(0.5*((uv[t[1]][0]-uv[t[0]][0])*(uv[t[2]][1]-uv[t[0]][1])-(uv[t[1]][1]-uv[t[0]][1])*(uv[t[2]][0]-uv[t[0]][0])) for t in local)
            W+=w; A+=a; D=a/w; floor_cell+=w*(2+D+1/D)
        Dg=A/W; floor_global=W*(2+Dg+1/Dg)
        row={'solve':f"{name}#{index}",'arm':arm,'weight':W,'map_area':A,'floor_isometry':4*W,'floor_global':floor_global,'floor_cells':floor_cell}
        C.write_problem(maps, prob)
        x0,rows=read_problem(prob); tgt=rows[:,:6].reshape(-1,3,2); wt=rows[:,6]
        for label,stop,env in (('held',"1e-3",None),('held_eps1e-6',"1e-3",{'DISPROVE_EPS':'1e-6'}),('held_eps1e-14',"1e-3",{'DISPROVE_EPS':'1e-14'}),('held_stop1e-9',"1e-9",None)):
            st,rv,x1=drive(3,stop,env)
            E1,d1,_=energy(tgt,wt,current(rows,x1)); fl,_,_=exact_flips(current(rows,x1))
            row[label]={'E_start':st['energy_start'],'E_end_driver':st['energy_end'],'E_end_mine_eps1e-10':E1,'rounds':st['rounds'],'updates':st['updates'],'converged':st['converged'],'small':st['small_steps'],'flips_mine':fl,'failed_searches':rv['failed_searches']}
        for rule in (1,2):
            st,rv,x1=drive(rule,"1e-3")
            row['held_rule%d'%rule]={'rounds':st['rounds'],'failed_searches':rv['failed_searches'],'small':st['small_steps']}
        stats,nslide=write_slide(maps,arc_of,nv,dump,prob)
        x0,rows=read_problem(prob); tgt=rows[:,:6].reshape(-1,3,2); wt=rows[:,6]
        E0,d0,_=energy(tgt,wt,current2(rows,x0))
        for label,stop in (('slide',"1e-3"),('slide_stop1e-9',"1e-9")):
            st,rv,x1=drive(3,stop)
            cur=current2(rows,x1)
            E1,d1,_=energy(tgt,wt,cur); fl,_,amin=exact_flips(cur)
            row[label]={'E_start':st['energy_start'],'E_start_mine':E0,'E_end_driver':st['energy_end'],'E_end_mine':E1,'rounds':st['rounds'],'updates':st['updates'],'converged':st['converged'],'small':st['small_steps'],'flips_mine':fl,'min_area':amin,
                        'failed_searches':rv['failed_searches'],'sliding_classes':stats['sliding'],'held_classes':stats['held'],'slide_unknowns':nslide,'largest_slide':float(np.abs(x1[x0==0.0]).max()) if nslide else 0.0}
        out.write(json.dumps(row)+'\n'); out.flush()
    print(name,index,flush=True)
for p in (prob,xout):
    if os.path.exists(p): os.remove(p)
