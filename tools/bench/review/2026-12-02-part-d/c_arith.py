# SPDX-License-Identifier: GPL-3.0-or-later
import json, collections, sys
rows=[json.loads(l) for l in open(sys.argv[1])]
print('rows',len(rows))
key=collections.Counter((r['solve'],r['arm'],r['rule']) for r in rows)
print('distinct',len(key),'dups',sum(v>1 for v in key.values()), 'solves',len({r['solve'] for r in rows}))
tot=collections.defaultdict(collections.Counter)
for r in rows:
    t=tot[(r['arm'],r['rule'])]
    for k in ('rounds','updates','small_steps','cut_by_validity','inverted_after','inverted_before','converged','triangles','variables'):
        t[k]+=r[k]
    t['n']+=1
    t['es']+=r['energy_start']; t['ee']+=r['energy_end']
    t['higher']+= r['energy_end']>r['energy_start']
    t['mindet_after_min']=min(t.get('mindet_after_min',1e9),r['min_det_after'])
    t['mindet_before_min']=min(t.get('mindet_before_min',1e9),r['min_det_before'])
    t['mindet_same']+= r['min_det_after']==r['min_det_before']
for k in sorted(tot): print(k,dict(tot[k]))
by=collections.defaultdict(dict)
for r in rows: by[(r['solve'],r['arm'])][r['rule']]=r
worst=0; 
for k,d in by.items():
    e=[d[i]['energy_end'] for i in (1,2,3)]
    s=[d[i]['energy_start'] for i in (1,2,3)]
    assert max(s)==min(s),(k,s)
    spread=(max(e)-min(e))/min(e)
    if spread>worst: worst=spread; wk=k
print('worst end-energy spread over rules %.5f%%'%(100*worst),wk)
for arm in ('split','snap'):
    print(arm,'rounds r1,r2,r3',[tot[(arm,i)]['rounds'] for i in (1,2,3)])
s=tot[('split',3)]; n=tot[('snap',3)]
for i in (1,2,3):
    s=tot[('split',i)]; n=tot[('snap',i)]
    print('rule',i,'start ratio %.4f end ratio %.4f'%(n['es']/s['es'], n['ee']/s['ee']), 'sums split %.0f->%.0f snap %.0f->%.0f'%(s['es'],s['ee'],n['es'],n['ee']), 'drop split %.2f%% snap %.2f%%'%(100*(1-s['ee']/s['es']),100*(1-n['ee']/n['es'])))
rr=sorted(r['rounds'] for r in rows); print('rounds min/max',rr[0],rr[-1], collections.Counter(r['rounds'] for r in rows))
dr=sorted(100*(1-r['energy_end']/r['energy_start']) for r in rows); print('drop%% min/med/max %.2f %.2f %.2f'%(dr[0],dr[len(dr)//2],dr[-1]))
# per-solve rule3 vs rule1 rounds
more=sum(by[k][3]['rounds']>by[k][1]['rounds'] for k in by); less=sum(by[k][3]['rounds']<by[k][1]['rounds'] for k in by)
print('rule3 more rounds than rule1 in',more,'fewer in',less,'of',len(by))
more=sum(by[k][3]['rounds']>by[k][2]['rounds'] for k in by); less=sum(by[k][3]['rounds']<by[k][2]['rounds'] for k in by)
print('rule3 more rounds than rule2 in',more,'fewer in',less,'of',len(by))
print('rule3 end energy higher than rule1 in',sum(by[k][3]['energy_end']>by[k][1]['energy_end'] for k in by),'lower in',sum(by[k][3]['energy_end']<by[k][1]['energy_end'] for k in by))
print('converged flags',collections.Counter((r['arm'],r['rule'],r['converged']) for r in rows))
print('updates',collections.Counter(r['updates'] for r in rows))
