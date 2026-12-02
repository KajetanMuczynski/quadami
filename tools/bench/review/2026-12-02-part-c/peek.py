# SPDX-License-Identifier: GPL-3.0-or-later
import json,sys,pathlib,collections
root=pathlib.Path(sys.argv[1])/sys.argv[2]
c=collections.Counter()
for p in sorted(root.glob("*/*/u*/stages.jsonl")):
    for line in p.read_text().splitlines():
        r=json.loads(line)
        if "tmesh_traced" not in r: continue
        c["solves"]+=1
        c["traced"]+=r["tmesh_traced"]==1
        if "tq_failure" in r:
            c["fail%d"%int(r["tq_failure"])]+=1
        c["dump"]+="tq_dump" in r
        if "tq_dump" in r and c["dump"]==1:
            print({k:v for k,v in r.items() if k!="tq_dump"})
            d=json.loads(r["tq_dump"])
            print(len(d["nodes"]),len(d["edges"]),len(d["cells"]))
            print(list(d["nodes"].items())[:3]); print(d["edges"][:3]); print(d["cells"][:2])
print(c)
