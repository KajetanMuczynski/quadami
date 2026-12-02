# SPDX-License-Identifier: GPL-3.0-or-later
"""Attack 2, systematic: walk downhill from the run's numbers by subtracting random circuits, keeping a step
only when the transcribed valid() accepts it (what stage II would allow, without the energy test). Every
kept state is then tested with the quad certificate. A kept state that fails it is a hole in valid()."""
import sys, json, random, collections
sys.path.insert(0, "/tmp/disprove_c")
import fuzz2 as fz, mycheck, quadcert, port_valid
run, set_name, attempts, seed = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
only = sys.argv[5] if len(sys.argv) > 5 else ""
rng = random.Random(seed)
c = collections.Counter(); holes = []
for name, record, dump in mycheck.dumps(run, set_name):
    if dump is None or not name.startswith(only): continue
    port = port_valid.Port(dump); edges = dump["edges"]; x = [e[6] for e in edges]
    cone_free = int(record["tmesh_cones"]) == 0
    c["solves"] += 1
    tries = attempts * (6 if cone_free else 1)
    for _ in range(tries):
        positive = [i for i in range(len(edges)) if x[i] > 0]
        if not positive: break
        strip = fz.circuit(port, x, rng.choice(positive), rng)
        if strip is None: continue
        for f, n in strip.items(): x[f] -= n
        if not port.valid(x):
            for f, n in strip.items(): x[f] += n
            c["refused by valid()"] += 1
            continue
        c["kept"] += 1
        d = fz.with_x(dump, x)
        cert = quadcert.certificate(d)
        if quadcert.is_bad(cert):
            c["kept but not a quad mesh"] += 1
            if not any(h["solve"] == name for h in holes):
                c["solves with a hole"] += 1
                c["...of them cone-free"] += cone_free
                holes.append({"solve": name, "x": list(x), "defects": quadcert.is_bad(cert), "faces": cert["faces"], "cones": int(record["tmesh_cones"]),
                              "author_new_c3": fz.tmesh_check_new.check(d)["c3"]})
            break
print(set_name, only, dict(c))
for h in holes[:8]: print("  ", h)
json.dump(holes, open("/tmp/disprove_c/descent_holes_%s.json" % set_name, "w"))
