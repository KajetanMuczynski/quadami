# SPDX-License-Identifier: GPL-3.0-or-later
"""The reviewer's first rule for border nodes (quarters x 90) was wrong: tmesh.cpp slotsOf() counts directions, so an open
fan has (last ordinal - first ordinal) quarter turns. The reported border-node failures are judged again with that rule."""
import json, re, sys, collections
C=collections.Counter()
for l in open(sys.argv[1]):
    r=json.loads(l)
    n=r.get('B',{}).get('vertex whose angles do not add up to its quarters (360 if regular, 180 on a border)',0)
    if not n: continue
    C['solve-arms with such failures']+=1; C['failures']+=n
    listed=[e for e in r['examples'] if e.startswith('vertex ')]
    C['listed']+=len(listed)
    for e in listed:
        m=re.match(r"vertex (\S+): angle sum ([-\d.]+), wanted ([\d.]+) \(node record (.*)\)$",e)
        rec=json.loads(m.group(4)) if m.group(4)!='None' else None
        s=float(m.group(2))
        if rec is None or rec[2]==1: C['NOT a border node: real failure']+=1; print(r['solve'],r['arm'],e); continue
        ords=[x[2] for x in rec[3]]
        want=90.0*(max(ords)-min(ords))
        C['border node, angle equals (last-first ordinal) x 90' if abs(s-want)<1e-6 else 'border node, angle differs from that too']+=1
    other={k:v for k,v in r['B'].items() if not k.startswith('vertex whose')}
    if other: C['with other B failures']+=1
print(sys.argv[1],dict(C))
