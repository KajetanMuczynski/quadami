# SPDX-License-Identifier: GPL-3.0-or-later
import json, collections
a={(r['solve'],r['arm'],r['rule']):r for r in map(json.loads,open('/home/claude/ar-work/p6_axe.jsonl'))}
b={(r['solve'],r['arm'],r['rule']):r for r in map(json.loads,open('/home/claude/ar-work/p6_axe_stop.jsonl'))}
print('keys equal',set(a)==set(b))
for arm in ('split','snap'):
    for rule in (1,2,3):
        ks=[k for k in a if k[1]==arm and k[2]==rule]
        es=sum(a[k]['energy_start'] for k in ks); e1=sum(a[k]['energy_end'] for k in ks); e2=sum(b[k]['energy_end'] for k in ks)
        print(arm,rule,'start %.0f  end(stop 1e-3) %.0f (-%.2f%%)  end(stop 1e-9) %.0f (-%.2f%%)'%(es,e1,100*(1-e1/es),e2,100*(1-e2/es)),
              'rounds',sum(a[k]['rounds'] for k in ks),'->',sum(b[k]['rounds'] for k in ks),
              'converged',sum(b[k]['converged'] for k in ks),'updates max',max(b[k]['updates'] for k in ks),
              'small',sum(b[k]['small_steps'] for k in ks),'cut',sum(b[k]['cut_by_validity'] for k in ks),'flipped',sum(b[k]['inverted_after'] for k in ks),
              'start same',all(a[k]['energy_start']==b[k]['energy_start'] for k in ks))
        extra=[100*(a[k]['energy_end']-b[k]['energy_end'])/a[k]['energy_start'] for k in ks]
        print('    extra drop per run %% of start: min %.3f median %.3f max %.3f'%(min(extra),sorted(extra)[len(extra)//2],max(extra)), 'rounds per run with late stop', sorted(b[k]['rounds'] for k in ks))
