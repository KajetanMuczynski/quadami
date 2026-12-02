# SPDX-License-Identifier: GPL-3.0-or-later
import json, collections
rows=[json.loads(l) for l in open('/tmp/disprove_d/c_verify.jsonl')]
print('runs',len(rows),'solves',len({r['solve'] for r in rows}))
print('author values reproduced on all fields:',sum(all(r['author_same'].values()) for r in rows),'of',len(rows))
mism=collections.Counter(k for r in rows for k,v in r['author_same'].items() if not v); print('fields that differ from the author jsonl',dict(mism))
rel=lambda a,b: abs(a-b)/abs(b)
print('max rel diff start energy driver vs mine(file)',max(rel(r['E_start_driver'],r['E_start_mine_file']) for r in rows),'mine(maps) vs mine(file)',max(rel(r['E_start_mine_maps'],r['E_start_mine_file']) for r in rows))
print('max rel diff end energy driver vs mine',max(rel(r['E_end_driver'],r['E_end_mine']) for r in rows))
print('max rel diff min det start',max(rel(r['mindet_driver'],r['mindet_mine']) for r in rows),'end',max(rel(r['mindet_end_driver'],r['mindet_end_mine']) for r in rows))
print('triangles dropped by driver (target area<=0 or weight<=0):',sum(r['dropped_by_driver'] for r in rows if r['rule']==1),'file triangles',sum(r['file_triangles'] for r in rows if r['rule']==1))
print('flips at start (mine, exact):',sum(r['flips_start_mine'] for r in rows),' flips at end (mine, exact for |area|<1e-6):',sum(r['flips_end_mine'] for r in rows),' runs with any:',sum(r['flips_end_mine']>0 for r in rows),' smallest end area',min(r['min_area_end'] for r in rows),' triangles sign-checked exactly',sum(r['exact_checked_end'] for r in rows))
print('small steps',sum(r['small_steps'] for r in rows),'energy ended higher',sum(r['E_end_mine']>r['E_start_mine_file'] for r in rows))
rv=collections.Counter()
for r in rows:
    if r['rule']==3: rv.update(r['review'])
print('rule 3 bound check over all Newton steps:',dict(rv))
for arm in ('split','snap'):
    print(arm,'rounds',[sum(r['rounds'] for r in rows if r['arm']==arm and r['rule']==k) for k in (1,2,3)], 'E start %.0f'%sum(r['E_start_mine_file'] for r in rows if r['arm']==arm and r['rule']==1),'E end',['%.0f'%sum(r['E_end_mine'] for r in rows if r['arm']==arm and r['rule']==k) for k in (1,2,3)])
by=collections.defaultdict(dict)
for r in rows: by[(r['solve'],r['arm'])][r['rule']]=r['E_end_mine']
sp=sorted(((max(d.values())-min(d.values()))/min(d.values())*100,k) for k,d in by.items())
print('end-energy spread across rules, worst three (%):',sp[-3:]); print('pairs over 0.02 %:',sum(s>0.02 for s,_ in sp))
