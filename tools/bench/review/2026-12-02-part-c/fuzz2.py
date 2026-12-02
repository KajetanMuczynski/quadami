#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Negative controls and differential test: change the numbers of real dumps and compare
  A  the author's checker (tools/bench/tmesh_check.py check(), C1 and C3)
  P  the transcription of the quantizer's own valid()
  F  my fibre check (V1, V2, V3; T = a fibre that is not contractible)
  Q  my quad-mesh certificate
"""
import collections, copy, json, random, sys
sys.path.insert(0, "/tmp/disprove_c")
import importlib.util
import mycheck, quadcert, port_valid
def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
tmesh_check = _load("/tmp/disprove_c/author_old/tmesh_check_old.py", "tmesh_check_old")      # ee8b14f8
tmesh_check_new = _load("/tmp/disprove_c/author_new/tmesh_check_new.py", "tmesh_check_new")  # 9f155566


def with_x(dump, x):
    d = {"nodes": dump["nodes"], "cells": dump["cells"], "edges": [e[:6] + [x[i]] for i, e in enumerate(dump["edges"])]}
    return d


def circuit(port, x, e, rng, need=1):
    """A random circuit of D through edge e using only edges with x >= 1; {edge: times crossed}."""
    occs = port.edge_occ[e]
    if len(occs) != 2:
        return None
    start = occs[0]
    prev = {start: None}
    frontier = [start]
    found = None
    while frontier and found is None:
        nxt = []
        rng.shuffle(frontier)
        for here in frontier:
            _, c, s, _ = port.occ[here]
            outs = list(port.cell_occ[c][(s + 2) % 4])
            rng.shuffle(outs)
            for out in outs:
                f = port.occ[out][0]
                if x[f] < 1:
                    continue
                t = port.twin(out)
                if t == start:
                    found = here
                    break
                if t is None or t in prev:
                    continue
                prev[t] = here
                nxt.append(t)
            if found is not None:
                break
        frontier = nxt
    if found is None:
        return None
    strip = collections.Counter()
    o = found
    while o is not None:
        strip[port.occ[o][0]] += 1
        o = prev[o]
    if any(x[f] < k for f, k in strip.items()):
        return None
    return strip


def verdicts(dump, port, x, slow=True):
    d = with_x(dump, x)
    a = tmesh_check.check(d)
    b = tmesh_check_new.check(d)
    res, _ = mycheck.analyze(d)
    f_bad = res["c1"] or res["V1_critical_nodes_together"] or res["V2_critical_node_on_foreign_line"] or res["V3_zero_run_to_critical"]
    t_bad = res["T_fibres_not_contractible"]
    p = port.valid(x) if not res["c1"] else None
    q = None
    if not res["c1"]:
        q = not quadcert.is_bad(quadcert.certificate(d))
    return {"A_c1": a["c1"] > 0, "A_c3": a["c3"] > 0, "B_c1": b["c1"] > 0, "B_c3": b["c3"] > 0, "P": p, "F": not f_bad, "T": not t_bad, "Q": q,
            "V1": res["V1_critical_nodes_together"], "V2": res["V2_critical_node_on_foreign_line"], "V3": res["V3_zero_run_to_critical"]}


def main():
    run, set_name, every, seed = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
    rng = random.Random(seed)
    table = collections.Counter()
    examples = collections.defaultdict(list)
    k = -1
    for name, record, dump in mycheck.dumps(run, set_name):
        if dump is None:
            continue
        k += 1
        if k % every:
            continue
        port = port_valid.Port(dump)
        edges = dump["edges"]
        x0 = [e[6] for e in edges]
        nodes = {int(a): b for a, b in dump["nodes"].items()}
        cases = []
        # 0 the unchanged numbers
        cases.append(("unchanged", x0))
        # controls that break consistency
        e = rng.randrange(len(edges))
        x = list(x0); x[e] += 1
        cases.append(("plus1_one_edge", x))
        cc = [i for i, ed in enumerate(edges) if nodes[ed[0]][0] and nodes[ed[1]][0] and ed[0] != ed[1] and x0[i] > 0]
        if cc:
            x = list(x0); x[rng.choice(cc)] = 0
            cases.append(("zero_one_critical_critical_edge", x))
        cases.append(("all_zero", [0] * len(edges)))
        # consistent: an edge between two critical nodes taken to 0 by subtracting circuits
        rng.shuffle(cc)
        for e in cc[:3]:
            x = list(x0)
            for _ in range(200):
                if x[e] == 0:
                    break
                strip = circuit(port, x, e, rng)
                if strip is None:
                    break
                for f, n in strip.items():
                    x[f] -= n
            if x[e] == 0:
                cases.append(("critical_critical_edge_to_0_consistent", x))
        # consistent: one random circuit subtracted
        positive = [i for i in range(len(edges)) if x0[i] > 0]
        for _ in range(10):
            e = rng.choice(positive)
            strip = circuit(port, x0, e, rng)
            if strip is None:
                continue
            x = list(x0)
            for f, n in strip.items():
                x[f] -= n
            cases.append(("one_circuit_subtracted", x))
        # consistent: a chain of subtractions
        x = list(x0)
        for step in range(20):
            positive = [i for i in range(len(edges)) if x[i] > 0]
            if not positive:
                break
            strip = circuit(port, x, rng.choice(positive), rng)
            if strip is None:
                continue
            for f, n in strip.items():
                x[f] -= n
            if step in (2, 4, 7, 12, 19):
                cases.append(("chain_of_%d_subtractions" % (step + 1), list(x)))
        for kind, x in cases:
            v = verdicts(dump, port, x)
            key = (kind, "Aold:" + ("c1" if v["A_c1"] else ("c3" if v["A_c3"] else "ok")), "Anew:" + ("c1" if v["B_c1"] else ("c3" if v["B_c3"] else "ok")),
                   "P:" + {True: "ok", False: "bad", None: "-"}[v["P"]],
                   "F:" + ("ok" if v["F"] else "bad"), "T:" + ("ok" if v["T"] else "bad"),
                   "Q:" + {True: "ok", False: "bad", None: "-"}[v["Q"]])
            table[key] += 1
            if len(examples[key]) < 3:
                examples[key].append((name, [i for i in range(len(x)) if x[i] != x0[i]][:12], [x[i] for i in range(len(x)) if x[i] != x0[i]][:12]))
        print(name, len(cases), flush=True)
    print("TABLE", run, set_name, "every", every, "seed", seed)
    for key in sorted(table):
        print("  %5d  %s" % (table[key], "  ".join(key)))
    json.dump({" | ".join(k): v for k, v in examples.items()}, open("/tmp/disprove_c/fuzz2_examples_%s_%d.json" % (set_name, seed), "w"))


if __name__ == "__main__":
    main()
