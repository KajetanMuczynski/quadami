# SPDX-License-Identifier: GPL-3.0-or-later
import json, statistics, collections
for name in ('axe','primitives','closed'):
    rows=[json.loads(l) for l in open(f'/home/claude/ar-work/p6_{name}.jsonl')]
    by=collections.defaultdict(dict)
    for r in rows:
        if r['rule']==3: by[r['solve']][r['arm']]=r
    rs=[(d['snap']['energy_start']/d['split']['energy_start'], d['snap']['energy_end']/d['split']['energy_end']) for d in by.values() if d['split']['energy_start']>0 and d['snap']['energy_start']>0]
    zero=sum(1 for d in by.values() if d['split']['energy_start']==0 or d['snap']['energy_start']==0)
    novar=sum(1 for r in rows if r['variables']==0)
    drops=[100*(1-r['energy_end']/r['energy_start']) for r in rows if r['energy_start']>0 and r['rule']==3]
    print(f"{name}: solves {len(by)}; snap/split energy per solve (rule 3): start median {statistics.median(a for a,b in rs):.3f} (min {min(a for a,b in rs):.3f}, max {max(a for a,b in rs):.3f}), end median {statistics.median(b for a,b in rs):.3f}; snap higher at start in {sum(a>1 for a,b in rs)} of {len(rs)}; at the end in {sum(b>1 for a,b in rs)}; runs with zero energy {zero}; runs with no unknowns {novar}; drop % per run (rule 3) median {statistics.median(drops):.1f} min {min(drops):.1f} max {max(drops):.1f}; rounds max {max(r['rounds'] for r in rows)}; small steps {sum(r['small_steps'] for r in rows)}; flipped at end {sum(r['inverted_after'] for r in rows)}")
