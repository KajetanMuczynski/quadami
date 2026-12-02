# SPDX-License-Identifier: GPL-3.0-or-later
import sys, json, collections
sys.path.insert(0,'/home/claude/quadami/tools/bench')
import tmesh_embed as E
run,setn=sys.argv[1],sys.argv[2]
C=collections.Counter()
for name,index,rec in E.records(run,setn):
    C['records']+=1
    if not rec.get('tq_dump'): C['no tq_dump']+=1; continue
    g=E.parse(rec['tgeom']); d=json.loads(rec['tq_dump'])
    C['solves']+=1
    C['faces']+=len(g['faces'])
    for a,(n0,n1,cr,one) in enumerate(g['arcs']):
        C['arcs']+=1; C['loop arcs']+= n0==n1; C['one-sided arcs']+=one; C['critical arcs']+=cr
        C['arc with no merged edge']+= d['arcs'][a]<0
    pairs=collections.Counter(frozenset((a[0],a[1])) for a in g['arcs'])
    C['parallel arc pairs']+=sum(v>1 for v in pairs.values())
    for n,(kind,cr,a,b,c) in enumerate(g['nodes']):
        C['node kind %d'%kind]+=1; C['node unplaced']+= a<0; C['node critical']+=cr
        C['node in dump']+= str(n) in d['nodes']
    for k,(cr,q,cyc,ent) in d['nodes'].items():
        C['dump node quarters=%d cyclic=%d crit=%d entries=%d'%(q,cyc,cr,len(ent))]+=1
    for e in d['edges']:
        C['edges']+=1; C['edge loop']+= e[0]==e[1]; C['edge stageI<1']+= e[5]<1; C['edge stageI nonint']+= e[5]!=int(e[5])
    for c,steps in enumerate(g['cells']):
        C['cells']+=1; C['cell corners=%d'%sum(s[2] for s in steps)]+=1
        arcs=[s[0] for s in steps]
        C['cell with arc twice']+= len(set(arcs))!=len(arcs)
        es=[d['arcs'][a] for a in arcs]
        # same merged edge appearing in non-consecutive runs
        runs=[es[i] for i in range(len(es)) if es[i]!=es[i-1]]
        C['cell with merged edge in two runs']+= len(runs)!=len(set(runs)) and len(runs)>1
    C['tq_implied_quads_one missing']+= rec.get('tq_implied_quads_one') is None
    C['continuous_flipped>0']+= rec.get('continuous_flipped',0)>0
    C['continuous_degenerate>0']+= rec.get('continuous_degenerate',0)>0
    C['tmesh_bad_faces>0']+= rec.get('tmesh_bad_faces',0)>0
for k in sorted(C): print(k,C[k])
