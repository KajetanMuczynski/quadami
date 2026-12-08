#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""Author's check of the reviewer's "stuck in every order on valid numbers" (research, TODO 5.7).

    confirm_stuck.py RUN_DIR SET SEED N_EACH OUT.jsonl [--any] [--folds-only]

The same draws as reviewer/fold_fuzz.py (same seed, same selection, so its code picks them), then, per draw:
- the assumptions by classes.py (the author's code, not the reviewer's model);
- today's step Z as the gate runs it (receiver first, 8 orders), not only the reviewer's plain order;
- where it is stuck on "a zero stretch between two nodes that cannot move": what the two nodes are (a critical
  node, a node on a held line: two or more held walls beside the stretch, or a node with an open fan), and
  whether the stretch is there before any strip is handled.
Lane P: nothing of the pipeline is changed."""
import sys, json, collections, random, pathlib
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1])); sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE / "reviewer"))
import tmesh_embed as E
import tmesh_zero as Z
import classes, rev, fuzz, orders


class Why:
    """Mixin: remember the two ends of the stretch step Z gives up on."""
    def kind(self, a, first):
        if a in self.critical:
            return "critical node"
        order, closed = self.fan(a, first, True)
        held = sum(bool(self.wall[frozenset((a, u))][1]) for u in order)
        if closed:
            return "on a held line" if held > 1 else "movable?"
        return "open fan"

    def contract(self, stretch):
        a, b = stretch[0], stretch[-1]
        if a != b and self.movable(a, stretch[1]) is None and self.movable(b, stretch[-2]) is None:
            held = any(self.wall[frozenset(e)][1] for e in zip(stretch[:-1], stretch[1:]))
            same = self.lat.get(a) is not None and self.lat.get(a) == self.lat.get(b)
            self.why = (sorted((self.kind(a, stretch[1]), self.kind(b, stretch[-2]))), held, same, len(getattr(self, "handled", ())))
        return super().contract(stretch)


class Gate(Why, Z.Zero):
    pass


class Plain(Why, orders.Plain):
    def strip_order(self):
        strips = [c for c in range(len(self.cells)) if 0 in self.size[c] and self.size[c] != (0, 0)]
        self.order_used, self.finished, self.current, self.stuck_reading = list(strips), [], None, None
        return strips


def main(argv):
    run_dir, set_name, seed, n_each, out = argv[1], argv[2], int(argv[3]), int(argv[4]), argv[5]
    rng = random.Random(seed)
    recs = [(n, i, r) for n, i, r in E.records(run_dir, set_name) if r.get("tq_dump") and ("t150" in n or "--any" in argv)
            and len(json.loads(r["tq_dump"])["edges"]) <= 420]
    rng.shuffle(recs)
    want = {"fold": n_each, "no fold": 0 if "--folds-only" in argv else n_each}
    f = open(out, "a")
    for name, index, rec in recs:
        if not any(want.values()):
            break
        dump = json.loads(rec["tq_dump"])
        g, taken = None, collections.Counter()
        for k in range(80):
            x = fuzz.draw(dump, rng)
            if x is None:
                continue
            d2 = dict(dump)
            d2["edges"] = [e[:6] + [x[i]] for i, e in enumerate(dump["edges"])]
            m = rev.Model(d2)
            o = collections.Counter()
            o.update(m.classes()); o.update(m.fibres()); o.update(m.bad)
            if not m.solid_border or o["A0: cells whose opposite sides differ"] or o["A1: classes with first homology (GF2)"] \
                    or o["A2: closed chains of zero unit quads"] or o["A4: fibres with no end on a cell of non-zero size"] \
                    or o["classes with two or more critical nodes (A3)"]:
                continue
            kind = "fold" if o["folds: fibres that cross one strip twice"] else "no fold" if o["deepest fibre"] >= 2 else None
            if kind is None or not want[kind] or taken[kind] >= 2:
                continue
            want[kind] -= 1
            taken[kind] += 1
            if g is None:
                g = E.parse(rec["tgeom"])
            mine = classes.study(d2)
            failing = sorted(key for key, v in mine.items() if v and "(A" in key and "(A3)" not in key)
            row = {"name": name, "index": index, "draw": k, "kind": kind, "x": x, "classes.py failing": failing,
                   "classes.py A3": mine.get("classes with two or more critical nodes (A3)", 0),
                   "held arcs": sum(bool(a[2]) for a in g["arcs"]), "critical nodes": sum(bool(n[0]) for n in d2["nodes"].values())}
            for label, cls in (("plain", Plain), ("gate", Gate)):
                zero = cls(g, *Z.embeddings(g, "split"), d2)
                zero.why = None
                if label == "plain":
                    zero.orders = 1
                    zero.current = zero.stuck_reading = None
                reason = zero.run()
                row[label] = reason
                row[label + " why"] = zero.why if reason and "cannot move" in reason else None
            f.write(json.dumps(row) + "\n")
            f.flush()


if __name__ == "__main__":
    main(sys.argv)
