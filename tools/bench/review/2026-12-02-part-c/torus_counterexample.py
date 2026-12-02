# SPDX-License-Identifier: GPL-3.0-or-later
"""Attack 2: a cone-free torus whose traces do not close up (all 133 cone-free torus solves of `closed`
have this T-mesh: 5 nodes, 8 edges, 3 cells, no closed straight loop). Rule M1 only covers straight loops."""
import sys, json, collections
sys.path.insert(0, "/tmp/disprove_c"); sys.path.insert(0, "/home/claude/quadami/tools/bench")
import mycheck, tmesh_check, port_valid, port_quantizer, quadcert, fuzz
run = "/home/claude/ar-work/runs/f1aa5d60e318+1695cfb9"
for name, record, dump in mycheck.dumps(run, "closed"):
    if dump is not None and name.startswith("torus_0.03/fast-t2000/u0"):
        break
edges = dump["edges"]
x0 = [e[6] for e in edges]
print("T-mesh of", name, "ideal", [round(e[2], 3) for e in edges], "x", x0, "tq_loops", record["tq_loops"])
port = port_valid.Port(dump)

def report(label, x):
    d = fuzz.with_x(dump, x)
    a = tmesh_check.check(d)
    res, _ = mycheck.analyze(d)
    cert = quadcert.certificate(d)
    print("  %-42s x=%s  implied quads %d | author's check c1=%d c2=%d c3=%d | valid() transcription: %s | mine: V1=%d V2=%d V3=%d fibres not contractible=%d | quad mesh defects: %s" % (
        label, x, res["implied"], a["c1"], a["c2"], a["c3"], port.valid(x), res["V1_critical_nodes_together"], res["V2_critical_node_on_foreign_line"],
        res["V3_zero_run_to_critical"], res["T_fibres_not_contractible"], quadcert.is_bad(cert) or "none"))

print("T1: the real T-mesh, numbers changed by hand (all consistent)")
report("as written by the run", x0)
report("u-period 0 (e0,e1,e4,e5 = 0)", [0, 0, 2, 10, 0, 0, 2, 10])
report("v-period 0 (e2,e3,e6,e7 = 0)", [0, 171, 0, 0, 0, 171, 0, 0])
report("v-period 0, u unsheared", [1, 170, 0, 0, 1, 170, 0, 0])
report("all zero", [0] * 8)
json.dump(fuzz.with_x(dump, [0, 171, 0, 0, 0, 171, 0, 0]), open("/tmp/disprove_c/torus_zero_area_dump.json", "w"))

# is the same T-mesh the motorcycle graph of the thinner torus? lattice L1=(a+b,-c), L2=(a,c+d)
def motorcycle(a, b, c, d, reach=400):
    L1, L2 = (a + b, -c), (a, c + d)
    pts = [(i * L1[0] + j * L2[0], i * L1[1] + j * L2[1]) for i in range(-reach, reach + 1) for j in range(-reach, reach + 1) if (i, j) != (0, 0)]
    events = []
    for qx, qy in pts:
        if qx > 0 and abs(qy) < qx: events.append((qx, "u", abs(qy)))
        if qy > 0 and abs(qx) < qy: events.append((qy, "v", abs(qx)))
    events.sort()
    length = {"u": None, "v": None}; hit = {}
    for t, kind, at in events:
        other = "v" if kind == "u" else "u"
        if length[kind] is None and (length[other] is None or length[other] >= at):
            length[kind] = t; hit[kind] = at
        if length["u"] is not None and length["v"] is not None: break
    return length, hit

ideal = [e[2] for e in edges]
a, b, c, d = ideal[0], ideal[1], ideal[2], ideal[3]
print("motorcycle graph of the real lattice: trace lengths and where they end:", motorcycle(a, b, c, d), "expected u:", a + b, "at", c, " v:", c + d, "at", a)
for scale in (1 / 30.0,):
    thin = [v if i in (0, 1, 4, 5) else v * scale for i, v in enumerate(ideal)]
    print("T2: same torus with the v lengths x %.4f (ideal %s; v-period %.3f cells)" % (scale, [round(v, 3) for v in thin], thin[2] + thin[3]))
    print("  motorcycle graph of that lattice:", motorcycle(thin[0], thin[1], thin[2], thin[3]), "expected u:", thin[0] + thin[1], "at", thin[2], " v:", thin[2] + thin[3], "at", thin[0])
    s = port_quantizer.Solver(dump, thin)
    one, two = s.run()
    print("  transcribed solver: after stage I", one, "final", two, s.stats)
    report("  final of the transcribed solver", two)
