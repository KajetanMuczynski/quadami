# SPDX-License-Identifier: GPL-3.0-or-later
"""Claim D: the held mesh edges that stop being walls. Reviewer's instrumented run (monkeypatched
copies of the bound methods; the author's file is not changed).

    d_check.py [--arm split|snap] [--limit N] [--only NAME] [--verbose]

Prints, per lost held edge: its T-mesh edge and that edge's x (final and stage I), the two end
nodes of the T-mesh edge (critical? quarters), the node that moved, the walls at both ends before
step Z and at the moment of removal, the cells on both sides before and after; and the totals of
held length on T-mesh edges of length zero. Only indices and lengths are printed, no coordinates.
"""
import collections
import sys
import traceback

import common
from common import E, Z


def main(argv):
    arm = common.arg(argv, "--arm", "split")
    verbose = "--verbose" in argv
    total = collections.Counter()
    lens = collections.Counter()
    for tag, record, g, dump in common.solves(common.arg(argv, "--limit", None, int), common.arg(argv, "--only")):
        zero = Z.Zero(g, *Z.embeddings(g, arm), dump)
        if "--intervene" in argv:
            import d_intervene
            d_intervene.prepare(zero)
        edges, nodes = dump["edges"], {int(n): v for n, v in dump["nodes"].items()}
        x, x1 = zero.x, [e[5] for e in edges]
        wall0 = {e: list(w) for e, w in zero.wall.items()}
        label0 = list(zero.label)
        directed0 = dict(zero.directed)
        vertex_node = collections.defaultdict(list)
        for n, v in zero.node_vertex.items():
            vertex_node[v].append(n)
        at0 = collections.defaultdict(list)
        for e in wall0:
            p, q = tuple(e)
            at0[p].append(q)
            at0[q].append(p)
        # held length by the numbers
        held_all = sum(zero.length(*e) for e, w in wall0.items() if w[1])
        held_zero = sum(zero.length(*e) for e, w in wall0.items() if w[1] and x[w[0]] == 0)
        held_zero_edges = {w[0] for e, w in wall0.items() if w[1] and x[w[0]] == 0}
        held_edges = {w[0] for e, w in wall0.items() if w[1]}
        lens["held length"] += held_all
        lens["held length on T-mesh edges with x = 0"] += held_zero
        total["held T-mesh edges"] += len(held_edges)
        total["held T-mesh edges with x = 0"] += len(held_zero_edges)
        total["held mesh edges"] += sum(1 for w in wall0.values() if w[1])
        total["held mesh edges on T-mesh edges with x = 0"] += sum(1 for w in wall0.values() if w[1] and x[w[0]] == 0)
        total["T-mesh edges with x = 0"] += sum(v == 0 for v in x)
        flags = collections.Counter((e[3], bool(w)) for e, w in ((edges[k], k in held_edges) for k in range(len(edges))))
        for k, v in flags.items():
            total[f"T-mesh edges with critical flag {k[0]} and held walls {k[1]}"] += v
        removed = []
        remove = zero.remove_wall

        def spy(e, remove=remove, zero=zero):
            if zero.wall[e][1]:
                frames = [f.name for f in traceback.extract_stack()[:-1]]
                removed.append((e, list(zero.wall[e]), frames[-1], dict(state)))
            remove(e)
        zero.remove_wall = spy
        state = {}
        contract = zero.contract

        def watch(stretch, contract=contract, zero=zero):
            a, b = stretch[0], stretch[-1]
            state.clear()
            state.update(stretch=list(stretch), a=a, b=b, wdeg=(zero.wdeg[a], zero.wdeg[b]),
                         kinds=[zero.wall[frozenset(p)][0] for p in zip(stretch[:-1], stretch[1:])],
                         held=[zero.wall[frozenset(p)][1] for p in zip(stretch[:-1], stretch[1:])],
                         crit=(a in zero.critical, b in zero.critical),
                         sides=[(zero.label[zero.directed[(p, q)]] if (p, q) in zero.directed else None,
                                 zero.label[zero.directed[(q, p)]] if (q, p) in zero.directed else None)
                                for p, q in zip(stretch[:-1], stretch[1:])])
            contract(stretch)
        zero.contract = watch
        reason = zero.run()
        total["solves"] += 1
        total["stuck"] += bool(reason)
        total["author's count of held walls removed"] += zero.count["held walls removed"]
        lens["author's length of held walls lost"] += zero.count["length of held walls lost with zero stretches"]
        total["solves with a held wall removed"] += bool(removed)
        for e, w, caller, st in removed:
            p, q = tuple(e)
            kind = w[0]
            n0, n1 = edges[kind][0], edges[kind][1]
            length = zero.length(p, q)
            now_wall = e in zero.wall
            total["held edges removed"] += 1
            total[f"  removed in {caller}"] += 1
            total[f"  their T-mesh edge has x = {x[kind]}"] += 1
            total[f"  their T-mesh edge had stage-I x = {x1[kind]}"] += 1
            total["  the edge is a wall again at the end"] += now_wall
            if now_wall:
                total[f"    held flag at the end: {zero.wall[e][1]}, kind is a cut: {zero.wall[e][0] < 0}"] += 1
            lens["length of held edges removed"] += length
            lens["length of held edges removed and not walls at the end"] += 0.0 if now_wall else length
            crit = tuple(sorted((nodes[n0][0], nodes[n1][0])))
            total[f"  end nodes of the T-mesh edge critical: {crit}"] += 1
            total[f"  end nodes' quarters: {tuple(sorted((nodes[n0][1], nodes[n1][1])))}"] += 1
            total[f"  T-mesh edge's critical flag (dump): {edges[kind][3]}"] += 1
            # walls at the two ends of the T-mesh edge before step Z
            v0, v1 = zero.node_vertex[n0], zero.node_vertex[n1]
            deg0 = tuple(sorted((len(at0[v0]), len(at0[v1]))))
            total[f"  walls at the T-mesh edge's end vertices before step Z: {deg0}"] += 1
            for v in (v0, v1):
                others = [wall0[frozenset((v, u))] for u in at0[v] if wall0[frozenset((v, u))][0] != kind]
                key = sorted((("held" if h else "free") + (" x=0" if x[k] == 0 else " x>0")) for k, h in others)
                total[f"    other walls at a {'critical' if v in zero.critical else 'plain'} end before step Z: {key}"] += 1
            before = {label0[directed0[d]] if d in directed0 else None for d in ((p, q), (q, p))}
            after = {zero.label[zero.directed[d]] if d in zero.directed else None for d in ((p, q), (q, p))}
            sizes = sorted(zero.size[c] if c is not None else None for c in before)
            total[f"  cells beside it before step Z are zero cells: {sum(c is not None and 0 in zero.size[c] for c in before)} of {len(before)}"] += 1
            total[f"  cells beside it at the end: {len(after)} (same cell on both sides: {len(after) == 1})"] += 1
            if st:
                total[f"  the stretch: {len(st['stretch']) - 1} mesh edges, kinds {len(set(st['kinds']))}, all held {all(st['held'])}, ends critical {st['crit']}, walls at ends at the start of the contraction {st['wdeg']}"] += 1
            if verbose:
                print(f"  {tag}: edge of T-edge {kind} (x {x[kind]}, stage I {x1[kind]}, ideal {edges[kind][2]:.3f}, flag {edges[kind][3]}, line {edges[kind][4]}) nodes {n0}{nodes[n0][:3]} {n1}{nodes[n1][:3]} len {length:.4f} "
                      f"removed in {caller}; before cells {before} sizes {sizes}; after {after}; wall again {now_wall}; stretch kinds {st.get('kinds')} wdeg {st.get('wdeg')} crit {st.get('crit')} sides {st.get('sides')}")
    for k in total:
        print(f"{k}: {total[k]}")
    for k in lens:
        print(f"{k}: {lens[k]:.6f}")
    if lens["held length"]:
        print(f"share of held length on zero edges: {lens['held length on T-mesh edges with x = 0'] / lens['held length']:.4%}")
        print(f"share of held length lost: {lens['length of held edges removed and not walls at the end'] / lens['held length']:.4%}")


if __name__ == "__main__":
    main(sys.argv)
