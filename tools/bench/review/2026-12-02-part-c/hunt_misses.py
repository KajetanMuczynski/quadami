# SPDX-License-Identifier: GPL-3.0-or-later
"""Hunt for consistent, non-negative numbers on real T-meshes that the author's checker (both versions)
passes while they are invalid by the transcribed valid(), my fibre check and my quad certificate."""
import sys, json, random, collections
sys.path.insert(0, "/tmp/disprove_c")
import fuzz2 as fz, mycheck, quadcert, port_valid
run, set_name, per, seed = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
rng = random.Random(seed)
found = []; c = collections.Counter()
for name, record, dump in mycheck.dumps(run, set_name):
    if dump is None: continue
    port = port_valid.Port(dump); edges = dump["edges"]; x0 = [e[6] for e in edges]
    positive = [i for i in range(len(edges)) if x0[i] > 0]
    for _ in range(per):
        strip = fz.circuit(port, x0, rng.choice(positive), rng)
        if strip is None: continue
        x = list(x0)
        for f, n in strip.items(): x[f] -= n
        d = fz.with_x(dump, x)
        res, detail = mycheck.analyze(d)
        bad = res["V1_critical_nodes_together"] or res["V2_critical_node_on_foreign_line"] or res["V3_zero_run_to_critical"]
        new = fz.tmesh_check_new.check(d)["c3"] > 0
        c["states"] += 1; c["invalid by my fibre check"] += bool(bad); c["flagged by revised author's checker"] += new
        c["invalid, not flagged"] += bool(bad) and not new; c["valid, flagged"] += (not bad) and new
        if bool(bad) != new:
            old = fz.tmesh_check.check(d)["c3"] > 0
            p = port.valid(x); q = not quadcert.is_bad(quadcert.certificate(d))
            found.append({"solve": name, "x": x, "changed": {str(f): [x0[f], x[f]] for f in strip}, "author_old_flags": old, "author_new_flags": new,
                          "valid_transcription": p, "quad_certificate_ok": q, "V1": detail["V1"], "V2": detail["V2"], "V3": res["V3_zero_run_to_critical"]})
            c["  of the disagreements: valid() transcription agrees with me"] += (p == (not bad)); c["  quad certificate agrees with me"] += (q == (not bad))
print(set_name, dict(c))
json.dump(found, open("/tmp/disprove_c/author_disagreements_%s.json" % set_name, "w"))
for f in found[:6]: print("  ", {k: v for k, v in f.items() if k != "x"})
