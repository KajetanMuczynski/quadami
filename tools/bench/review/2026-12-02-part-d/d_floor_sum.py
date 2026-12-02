# SPDX-License-Identifier: GPL-3.0-or-later
import json, collections
rows=[json.loads(l) for l in open('/tmp/disprove_d/d_floor.jsonl')]
print('rows',len(rows))
for arm in ('split','snap'):
    rs=[r for r in rows if r['arm']==arm]
    S=lambda f: sum(f(r) for r in rs)
    E0=S(lambda r:r['held']['E_start']); 
    print(f"== {arm}: solves {len(rs)}; start {E0:.0f}; weight {S(lambda r:r['weight']):.0f}; map area {S(lambda r:r['map_area']):.0f}")
    for k,f in (('floor: isometry (4 x weight)',lambda r:r['floor_isometry']),('floor: total area held (Jensen, per solve)',lambda r:r['floor_global']),('floor: every cell\'s W x H held (Jensen, per cell)',lambda r:r['floor_cells'])):
        v=S(f); print(f"   {k}: {v:.0f} = {100*v/E0:.1f} % of start; most the energy could fall: {100*(1-v/E0):.1f} %")
    for lab in ('held','held_eps1e-6','held_eps1e-14','held_stop1e-9','slide','slide_stop1e-9'):
        e=S(lambda r:r[lab]['E_end_driver']); 
        print(f"   {lab:15}: end {e:.0f} (-{100*(1-e/E0):.2f} %), rounds {S(lambda r:r[lab]['rounds'])}, small steps {S(lambda r:r[lab]['small'])}, flips (mine) {S(lambda r:r[lab]['flips_mine'])}, failed searches {S(lambda r:r[lab]['failed_searches'])}, stopped by own rule {S(lambda r:r[lab]['converged'])}")
    print('   held rule1/rule2 failed searches',S(lambda r:r['held_rule1']['failed_searches']),S(lambda r:r['held_rule2']['failed_searches']))
    per=[(1-r['held']['E_end_driver']/r['held']['E_start'], 1-r['slide']['E_end_driver']/r['held']['E_start'], 1-r['floor_cells']/r['held']['E_start']) for r in rs]
    print('   per solve drop %%: held min/max %.1f/%.1f; slide min/max %.1f/%.1f; ceiling from cell sizes min/max %.1f/%.1f'%(100*min(p[0] for p in per),100*max(p[0] for p in per),100*min(p[1] for p in per),100*max(p[1] for p in per),100*min(p[2] for p in per),100*max(p[2] for p in per)))
    print('   solves where sliding ends lower than held:',sum(r['slide']['E_end_driver']<r['held']['E_end_driver'] for r in rs),'of',len(rs),'; slide start equals held start:',all(abs(r['slide']['E_start']-r['held']['E_start'])<1e-6*r['held']['E_start'] for r in rs), '; largest slide (cells)',max(r['slide']['largest_slide'] for r in rs))
    print('   eps effect on end energy, max rel:',max(abs(r['held_eps1e-6']['E_end_mine_eps1e-10']-r['held']['E_end_mine_eps1e-10'])/r['held']['E_end_mine_eps1e-10'] for r in rs),max(abs(r['held_eps1e-14']['E_end_mine_eps1e-10']-r['held']['E_end_mine_eps1e-10'])/r['held']['E_end_mine_eps1e-10'] for r in rs))
