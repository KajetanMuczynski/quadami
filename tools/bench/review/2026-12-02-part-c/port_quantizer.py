# SPDX-License-Identifier: GPL-3.0-or-later
"""Transcription into Python of the quantizer's solve (tmeshquantizer.cpp: weight 303-314, search 327-376,
cheapestStrip 386-416, usableStrip 420-444, stageOne 452-479, stageTwo 481-525), on top of the transcription
of valid(). Used (1) to replay real dumps from their ideal lengths, which tests the transcription, and (2) to
see what the method does on T-meshes that the runs do not contain. It is not the binary."""
import heapq, math, sys
sys.path.insert(0, "/tmp/disprove_c")
import port_valid

INF = math.inf


class Solver(port_valid.Port):
    def __init__(self, dump, ideal=None):
        super().__init__(dump)
        self.ideal = list(ideal) if ideal is not None else [e[2] for e in self.edges]
        self.n = len(self.edges)
        self.x = [0] * self.n
        self.has_border = any(len(self.edge_occ[e]) == 1 for e in range(self.n))
        self.stats = {"kept": 0, "refused_invalid": 0, "refused_worse": 0, "no_strip": 0, "stage_one_steps": 0, "stuck": 0}

    def weight(self, e, adding):
        if not adding and self.x[e] == 0:
            return INF
        eta = float(self.n)
        d = self.ideal[e] - float(self.x[e]) if adding else float(self.x[e]) - self.ideal[e]
        if d >= 1.0:
            return 1.0 / (d + 1.0)
        if d >= 0.0:
            return eta / (d + 1.0)
        return eta * eta * (1.0 - d)

    def search(self, start, adding, barred):
        r = {"distance": {}, "previous": {}, "circuitCost": INF, "borderCost": INF, "circuitLast": None, "borderLast": None, "borderExit": None}
        w0 = self.weight(self.occ[start][0], adding)
        r["distance"][start] = w0
        if w0 == INF:
            return r
        dist, prev = r["distance"], r["previous"]
        heap = [(w0, start)]
        while heap:
            d, here = heapq.heappop(heap)
            if d > dist[here]:
                continue
            if d >= (max(r["circuitCost"], r["borderCost"]) if self.has_border else r["circuitCost"]):
                break
            _, c, s, _ = self.occ[here]
            for out in self.cell_occ[c][(s + 2) % 4]:
                e = self.occ[out][0]
                nxt = self.twin(out)
                if nxt == start:
                    if d < r["circuitCost"]:
                        r["circuitCost"] = d
                        r["circuitLast"] = here
                    continue
                if barred[e]:
                    continue
                w = self.weight(e, adding)
                if w == INF:
                    continue
                if nxt is None:
                    if d + w < r["borderCost"]:
                        r["borderCost"] = d + w
                        r["borderLast"] = here
                        r["borderExit"] = out
                    continue
                if d + w < dist.get(nxt, INF):
                    dist[nxt] = d + w
                    prev[nxt] = here
                    heapq.heappush(heap, (d + w, nxt))
        return r

    def collect(self, found, last, strip):
        o = last
        while o is not None:
            e = self.occ[o][0]
            strip[e] = strip.get(e, 0) + 1
            o = found["previous"].get(o)

    def cheapest_strip(self, e, adding, barred):
        strip = {}
        occs = self.edge_occ[e]
        first = self.search(occs[0], adding, barred)
        if len(occs) == 1:
            if first["borderLast"] is not None:
                self.collect(first, first["borderLast"], strip)
                f = self.occ[first["borderExit"]][0]
                strip[f] = strip.get(f, 0) + 1
            return strip
        path_cost = INF
        second = None
        if self.has_border and first["borderLast"] is not None:
            second = self.search(occs[1], adding, barred)
            if second["borderLast"] is not None:
                path_cost = first["borderCost"] + second["borderCost"] - self.weight(e, adding)
        if first["circuitLast"] is not None and first["circuitCost"] <= path_cost:
            self.collect(first, first["circuitLast"], strip)
        elif path_cost < INF:
            self.collect(first, first["borderLast"], strip)
            f = self.occ[first["borderExit"]][0]
            strip[f] = strip.get(f, 0) + 1
            self.collect(second, second["borderLast"], strip)
            f = self.occ[second["borderExit"]][0]
            strip[f] = strip.get(f, 0) + 1
            strip[e] -= 1
        return strip

    def usable_strip(self, e, adding):
        barred = [0] * self.n
        for _ in range(self.n + 1):
            strip = self.cheapest_strip(e, adding, barred)
            if not strip or adding:
                return strip
            below = None
            for f in sorted(strip):
                if self.x[f] - strip[f] < 0:
                    below = f
            if below is None:
                return strip
            if below == e:
                break
            barred[below] = 1
        return {}

    def apply(self, strip, sign):
        for f, k in strip.items():
            self.x[f] += sign * k

    def energy(self):
        total = 0.0
        for e in range(self.n):
            d = float(self.x[e]) / self.ideal[e] - 1.0
            total += d * d
        return total

    def stage_one(self):
        barred = [0] * self.n
        stuck = set()
        while True:
            chosen, least = None, INF
            for e in range(self.n):
                if self.x[e] == 0 and e not in stuck and self.weight(e, True) < least:
                    least = self.weight(e, True)
                    chosen = e
            if chosen is None:
                break
            strip = self.cheapest_strip(chosen, True, barred)
            if not strip:
                stuck.add(chosen)
                continue
            self.apply(strip, 1)
            self.stats["stage_one_steps"] += 1
        self.stats["stuck"] = len(stuck)

    def stage_two(self, check_valid=True, log=None):
        cap = 200 * self.n
        while True:
            candidates = []
            for e in range(self.n):
                for adding in (False, True):
                    w = self.weight(e, adding)
                    if w < INF:
                        candidates.append((w, e, adding))
            candidates.sort()
            before = self.energy()
            improved = False
            for w, e, adding in candidates:
                strip = self.usable_strip(e, adding)
                if not strip:
                    self.stats["no_strip"] += 1
                    continue
                self.apply(strip, 1 if adding else -1)
                if not (self.energy() < before * (1.0 - 1e-12)):
                    self.stats["refused_worse"] += 1
                    self.apply(strip, -1 if adding else 1)
                    continue
                if check_valid and not self.valid(self.x):
                    self.stats["refused_invalid"] += 1
                    self.apply(strip, -1 if adding else 1)
                    continue
                improved = True
                self.stats["kept"] += 1
                if log is not None:
                    log.append((e, adding, dict(strip)))
                break
            if not improved:
                break
            if self.stats["kept"] >= cap:
                break

    def run(self):
        self.stage_one()
        one = list(self.x)
        if not self.stats["stuck"]:
            self.stage_two()
        return one, list(self.x)


if __name__ == "__main__":
    import collections, time, mycheck
    run, set_name, max_edges, budget = sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4])
    t0 = time.time()
    c = collections.Counter()
    for name, record, dump in mycheck.dumps(run, set_name):
        if dump is None or len(dump["edges"]) > max_edges:
            continue
        if time.time() - t0 > budget:
            c["skipped_for_time"] += 1
            continue
        s = Solver(dump)
        one, two = s.run()
        c["replayed"] += 1
        same1 = one == [e[5] for e in dump["edges"]]
        same2 = two == [e[6] for e in dump["edges"]]
        c["stage_I_identical"] += same1
        c["final_identical"] += same2
        same_counts = (s.stats["kept"] == int(record["tq_kept"]) and s.stats["refused_invalid"] == int(record["tq_refused_invalid"])
                       and s.stats["refused_worse"] == int(record["tq_refused_worse"]) and s.stats["stage_one_steps"] == int(record["tq_stage_one_steps"]))
        c["counters_identical"] += same_counts
        if not (same1 and same2 and same_counts):
            print("DIFFERS", name, same1, same2, s.stats, {k: record[k] for k in ("tq_kept", "tq_refused_invalid", "tq_refused_worse", "tq_stage_one_steps")})
    print(run.split("/")[-1], set_name, "edges <=", max_edges, dict(c), "%.0f s" % (time.time() - t0))
