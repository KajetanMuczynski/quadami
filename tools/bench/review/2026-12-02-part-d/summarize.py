# SPDX-License-Identifier: GPL-3.0-or-later
import json, sys, collections
rows=[json.loads(l) for l in open(sys.argv[1])]
print(sys.argv[1], 'rows', len(rows), 'solves', len({r['solve'] for r in rows}))
for arm in ('split','snap'):
    rs=[r for r in rows if r['arm']==arm]
    A=collections.Counter(); B=collections.Counter(); auth=collections.Counter(); bp=collections.Counter()
    worst=collections.defaultdict(float); nk=collections.Counter()
    for r in rs:
        A.update(r['A']); B.update(r.get('B',{})); auth.update(r.get('author_count',{})); bp.update(r['builder_problems'])
        for k,v in r.get('B_numbers',{}).get('worst',{}).items(): worst[k]=max(worst[k],v)
        nk.update(r.get('B_numbers',{}).get('node_kinds',{}))
    n=lambda k: sum(r['A_numbers'][k] for r in rs)
    print(f"== {arm}: solves {len(rs)}; with A failure {sum(bool(r['A']) for r in rs)}; with B failure {sum(bool(r.get('B')) for r in rs)}; with tq_dump {sum('B_numbers' in r for r in rs)}")
    print('  A failures', dict(A)); print('  B failures', dict(B)); print('  builder problems', dict(bp))
    print('  faces', sum(r['faces'] for r in rs), '-> triangles', n('triangles'), 'under 1 deg', n('under_1_degree'), 'under 0.1 deg', n('under_0.1_degree'), 'cells', sum(r['cells'] for r in rs), 'found', n('cells_found'), 'border edges', n('border_edges'))
    print('  worst area shift', max(r['A_numbers']['area_shift'] for r in rs), 'worst outside', max(r['A_numbers']['worst_outside_barycentric'] for r in rs), 'worst off plane', max(r['A_numbers']['worst_off_plane'] for r in rs), 'flat-parent pieces', n('flat_original_faces_pieces'))
    bs=[r for r in rs if 'B_numbers' in r]
    if bs:
        m=lambda k: sum(r['B_numbers'][k] for r in bs)
        print('  B: smallest area', min(r['B_numbers']['smallest_area'] for r in bs), 'under 1e-12:', m('under_1e-12'), 'under 1e-10:', m('under_1e-10'), 'quads', m('quads'), 'quantizer', sum(int(round(r['B_numbers']['quantizer_quads'])) for r in bs if r['B_numbers']['quantizer_quads'] is not None), 'map triangles', m('map_triangles'), 'P4 ambiguous', m('p4_ambiguous'), 'worst Tutte residual', max(r['B_numbers']['tutte_residual'] for r in bs), 'nodes not exactly whole', sum(r['B_numbers'].get('nodes_not_exactly_whole',0) for r in bs))
        print('  B worst deviations', {k: float('%.3g'%v) for k,v in worst.items()})
        print('  node kinds', dict(nk))
        print('  author counts', dict(auth))
    shown=0
    for r in rs:
        if (r['A'] or r.get('B')) and shown<12:
            shown+=1; print('   FAIL', r['solve'], arm, r['A'], r.get('B'), r['examples'][:3])
