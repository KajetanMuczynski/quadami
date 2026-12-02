# SPDX-License-Identifier: GPL-3.0-or-later
import json, collections, sys
rows=[json.loads(l) for l in open('/tmp/disprove_d2/damage.jsonl')]
for r in rows:
    if r['damage']=='clean':
        print('CLEAN',r['solve'],r['arm'],{k:r[k] for k in ('faces','tris','cells','mapped','dump_nodes','g_nodes','node_vertex','dump_nodes_with_vertex','node_kinds_checked','dump_q_hist','cleanA','cleanB')},'bbox',['%.3g'%x for x in r['bbox']])
agg=collections.OrderedDict()
for r in rows:
    if r['damage']=='clean': continue
    a=agg.setdefault(r['damage'],{'n':0,'caught':0,'by':collections.Counter(),'where':collections.Counter(),'miss':[]})
    a['n']+=1; a['caught']+=r['caught']; a['by'].update(r['by'].keys()); a['where'][(r['solve'].split('/')[0],r['arm'])]+=1
    if not r['caught']: a['miss'].append((r['solve'].split('/')[0],r['arm'],r['what'],r.get('flipped')))
for d,a in agg.items():
    print(f"\n{d}: caught {a['caught']}/{a['n']}  solve-arms {len(a['where'])}")
    for k,v in a['by'].most_common(6): print('     by',v,k)
    for m in a['miss'][:4]: print('     MISSED',m)
