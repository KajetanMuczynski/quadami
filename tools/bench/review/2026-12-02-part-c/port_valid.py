# SPDX-License-Identifier: GPL-3.0-or-later
"""A line-by-line transcription into Python of Quantizer::valid() (tmeshquantizer.cpp 533-607),
working from a dump, so that its logic can be exercised on changed numbers without a build.
It is NOT the binary: a transcription error here would be mine."""
import collections


class Port:
    def __init__(self, dump):
        self.nodes = {int(k): v for k, v in dump["nodes"].items()}
        self.edges = dump["edges"]
        self.cells = dump["cells"]
        self.occ = []                      # (edge, cell, side, index)
        self.cell_occ = []                 # per cell, per side: occurrence ids
        self.edge_occ = collections.defaultdict(list)
        self.junctions_of = collections.defaultdict(list)
        for c, cell in enumerate(self.cells):
            sides = []
            for s, (es, js) in enumerate(cell):
                ids = []
                for i, (e, j) in enumerate(zip(es, js)):
                    o = len(self.occ)
                    self.occ.append((e, c, s, i))
                    ids.append(o)
                    self.edge_occ[e].append(o)
                    self.junctions_of[j].append(o)
                sides.append(ids)
            self.cell_occ.append(sides)
        self.line_nodes = set()
        for e in self.edges:
            if e[3]:
                self.line_nodes.add((e[4], e[0]))
                self.line_nodes.add((e[4], e[1]))
        self.straight = {}
        for n, node in self.nodes.items():
            if node[2] and node[1] != 4:
                continue
            for ae, aend, ao in node[3]:
                for be, bend, bo in node[3]:
                    if ao >= 0 and bo == ao + 2:
                        self.straight[(ae, aend)] = (be, bend)
                        self.straight[(be, bend)] = (ae, aend)
        self.critical = [n for n, node in self.nodes.items() if node[0] and node[3]]

    def twin(self, o):
        pair = self.edge_occ[self.occ[o][0]]
        if len(pair) == 1:
            return None
        return pair[1] if pair[0] == o else pair[0]

    def valid(self, x):
        occ, cell_occ, cells, edges, nodes = self.occ, self.cell_occ, self.cells, self.edges, self.nodes
        def side_length(c, s):
            return sum(x[e] for e in cells[c][s][0])
        for start in self.critical:
            seen = set()
            stack = []
            def place(o, along):
                e, c, s, index = occ[o]
                width, height = side_length(c, 0), side_length(c, 1)
                before = sum(x[f] for f in cells[c][s][0][:index])
                q = before + along
                px = q if s == 0 else (width if s == 1 else (width - q if s == 2 else 0))
                py = 0 if s == 0 else (q if s == 1 else (height if s == 2 else height - q))
                if (c, px, py) not in seen:
                    seen.add((c, px, py))
                    stack.append((c, px, py))
            for o in self.junctions_of[start]:
                place(o, 0)
            while stack:
                c, px, py = stack.pop()
                width, height = side_length(c, 0), side_length(c, 1)
                critical_here = 0
                for s in range(4):
                    on = (py == 0) if s == 0 else ((px == width) if s == 1 else ((py == height) if s == 2 else (px == 0)))
                    if not on:
                        continue
                    q = px if s == 0 else (py if s == 1 else (width - px if s == 2 else height - py))
                    frm = 0
                    for i, o in enumerate(cell_occ[c][s]):
                        e = occ[o][0]
                        to = frm + x[e]
                        if q == frm:
                            node = cells[c][s][1][i]
                            if nodes[node][0]:
                                if node != start:
                                    return False
                                critical_here += 1
                        if frm <= q <= to:
                            if edges[e][3] and (edges[e][4], start) not in self.line_nodes:
                                return False
                            other = self.twin(o)
                            if other is not None:
                                place(other, x[e] - (q - frm))
                        frm = to
                if critical_here > 1:
                    return False
            for e0, end0, _ in nodes[start][3]:
                e, end = e0, end0
                steps = 0
                while steps <= len(edges) and x[e] == 0:
                    far = edges[e][1 - end]
                    if nodes[far][0]:
                        return False
                    onward = self.straight.get((e, 1 - end))
                    if onward is None:
                        break
                    e, end = onward
                    steps += 1
        return True
