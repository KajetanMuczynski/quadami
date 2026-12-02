# SPDX-License-Identifier: GPL-3.0-or-later
"""Claim C: the driver against the reviewer's own energy, determinants and end-state flips. Blade, all 20 solves, both arms, three rules."""
import sys, json, os, subprocess, collections, math
from fractions import Fraction as Fr
import numpy as np
import gridcheck as G
E, C = G.E, G.C
run='/home/claude/ar-work/runs/7d1b6062a7c5+e9f4d5ca'
EPS=1e-10
author={(r['solve'],r['arm'],r['rule']):r for r in map(json.loads,open('/home/claude/ar-work/p6_axe.jsonl'))}
out=open('/tmp/disprove_d/c_verify.jsonl','a')
only=sys.argv[1] if len(sys.argv)>1 else ''

def chi(d): return np.where(d>=0, .5*(d+np.sqrt(EPS*EPS+d*d)), .5*EPS*EPS/(np.sqrt(EPS*EPS+d*d)-d))
def energy(target, weight, cur):
    """target, cur: (n,3,2). Returns (energy, det J per triangle)."""
    e1=target[:,1]-target[:,0]; e2=target[:,2]-target[:,0]
    dS=e1[:,0]*e2[:,1]-e1[:,1]*e2[:,0]
    c1=cur[:,1]-cur[:,0]; c2=cur[:,2]-cur[:,0]
    # J = [c1 c2] [e1 e2]^-1 ; inverse of S = 1/dS [[e2y,-e2x],[-e1y,e1x]]
    j00=(c1[:,0]*e2[:,1]-c2[:,0]*e1[:,1])/dS; j01=(-c1[:,0]*e2[:,0]+c2[:,0]*e1[:,0])/dS
    j10=(c1[:,1]*e2[:,1]-c2[:,1]*e1[:,1])/dS; j11=(-c1[:,1]*e2[:,0]+c2[:,1]*e1[:,0])/dS
    d=j00*j11-j01*j10
    f=j00*j00+j01*j01+j10*j10+j11*j11
    per=weight*(f+d*d+1.0)/chi(d)
    return math.fsum(per), d, dS
def read_problem(path):
    with open(path) as f:
        nvar=int(f.readline()); x=np.array(f.readline().split(),dtype=float); ntri=int(f.readline())
        rows=np.array(f.read().split(),dtype=float).reshape(ntri,19)
    assert len(x)==nvar
    return x, rows
def current(rows, x):
    const=rows[:,7::2].reshape(-1,3,2); idx=rows[:,8::2].astype(int).reshape(-1,3,2)
    cur=const.copy(); m=idx>=0; cur[m]+=x[idx[m]]
    return cur
def exact_flips(cur, thresh=1e-6):
    c1=cur[:,1]-cur[:,0]; c2=cur[:,2]-cur[:,0]; a=c1[:,0]*c2[:,1]-c1[:,1]*c2[:,0]
    flips=int((a<=-thresh).sum()); exact=0
    for i in np.nonzero(np.abs(a)<thresh)[0]:
        p=[(Fr(float(cur[i,k,0])),Fr(float(cur[i,k,1]))) for k in range(3)]
        s=(p[1][0]-p[0][0])*(p[2][1]-p[0][1])-(p[1][1]-p[0][1])*(p[2][0]-p[0][0])
        flips+= s<=0; exact+=1
    return flips, exact, float(a.min())
prob='/tmp/disprove_d/prob.txt'; xout='/tmp/disprove_d/xout.txt'
for name,index,record in E.records(run,'axe'):
    if only not in name: continue
    g=E.parse(record['tgeom']); dump=json.loads(record['tq_dump'])
    mesh=E.Split(g).build(); s=E.snap(mesh)
    arms=[('split',C.CellMaps(g,mesh.pos,mesh.tris,mesh.tuv,mesh.arc_of,mesh.node_vertex,dump,5).run()),
          ('snap',C.CellMaps(g,mesh.pos,s[0],E.snap.tuv,s[2],s[3],dump,5).run())]
    for arm,maps in arms:
        # the reviewer's energy straight from the cells' maps (not through the problem file)
        tg=[]; cu=[]
        for cell,uv,local,reference,vertex_of,place3,fixed,on_side in maps.out:
            for t,r in zip(local,reference):
                tg.append(r); cu.append([uv[c] for c in t])
        tg=np.array(tg,dtype=float); cu=np.array(cu,dtype=float)
        e1=tg[:,1]-tg[:,0]; e2=tg[:,2]-tg[:,0]; w=0.5*(e1[:,0]*e2[:,1]-e1[:,1]*e2[:,0])
        dropped=int((w<=0).sum())
        keep=w>0
        E_maps, d_maps, _ = energy(tg[keep], w[keep], cu[keep])
        C.write_problem(maps, prob)
        x0, rows = read_problem(prob)
        tgt=rows[:,:6].reshape(-1,3,2); wt=rows[:,6]
        ee1=tgt[:,1]-tgt[:,0]; ee2=tgt[:,2]-tgt[:,0]; areaT=ee1[:,0]*ee2[:,1]-ee1[:,1]*ee2[:,0]
        kept=(areaT>0)&(wt>0)
        cur0=current(rows,x0)
        E_file, d_file, _ = energy(tgt[kept], wt[kept], cur0[kept])
        # unknowns only inside cells: every unknown belongs to one cell (cannot see from the file); constants are the borders
        for rule in (1,2,3):
            env=dict(os.environ); 
            if rule==3: env['DISPROVE_CHECK']='1'
            done=subprocess.run(['/tmp/disprove_d/driver_inst',prob,str(rule),'1e-3',xout],capture_output=True,text=True,env=env)
            lines=done.stdout.strip().split('\n'); st=json.loads(lines[0]); rv=json.loads(lines[1])
            x1=np.loadtxt(xout,ndmin=1)
            cur1=current(rows,x1)
            E_end, d_end, _ = energy(tgt[kept], wt[kept], cur1[kept])
            flips, exact, amin = exact_flips(cur1)  # ALL triangles of the file, dropped ones included
            flips0, exact0, amin0 = exact_flips(cur0)
            a=author[(f"{name}#{index}",arm,rule)]
            row={'solve':f"{name}#{index}",'arm':arm,'rule':rule,'file_triangles':len(rows),'driver_triangles':st['triangles'],'dropped_by_driver':int((~kept).sum()),'dropped_maps':dropped,
                 'E_start_driver':st['energy_start'],'E_start_mine_file':E_file,'E_start_mine_maps':E_maps,'mindet_driver':st['min_det_before'],'mindet_mine':float(d_file.min()),'mindet_maps':float(d_maps.min()),
                 'E_end_driver':st['energy_end'],'E_end_mine':E_end,'mindet_end_driver':st['min_det_after'],'mindet_end_mine':float(d_end.min()),
                 'flips_start_mine':flips0,'flips_end_mine':flips,'exact_checked_end':exact,'min_area_end':amin,'driver_inverted_after':st['inverted_after'],
                 'rounds':st['rounds'],'small_steps':st['small_steps'],'cut':st['cut_by_validity'],'converged':st['converged'],
                 'author_same':{k:(a[k]==st[k]) for k in ('rounds','updates','small_steps','cut_by_validity','energy_start','energy_end','inverted_after','min_det_before','min_det_after','converged','triangles','variables')},
                 'moved':float(np.abs(x1-x0).max()) if len(x0) else 0.0,'review':rv}
            out.write(json.dumps(row)+'\n'); out.flush()
    print(name,index,flush=True)
os.remove(prob); os.remove(xout)
