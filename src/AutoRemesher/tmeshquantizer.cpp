/*
 *  Copyright (C) 2026 Quadami contributors
 *
 *  This program is free software: you can redistribute it and/or modify
 *  it under the terms of the GNU General Public License as published by
 *  the Free Software Foundation, either version 3 of the License, or
 *  (at your option) any later version.
 *
 *  This program is distributed in the hope that it will be useful,
 *  but WITHOUT ANY WARRANTY; without even the implied warranty of
 *  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 *  GNU General Public License for more details.
 *
 *  You should have received a copy of the GNU General Public License
 *  along with this program.  If not, see <https://www.gnu.org/licenses/>.
 *
 *  SPDX-License-Identifier: GPL-3.0-or-later
 */
#include <AutoRemesher/TMeshQuantizer>

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <limits>
#include <map>
#include <numeric>
#include <queue>
#include <set>
#include <sstream>
#include <tuple>

namespace AutoRemesher {
namespace {

    const size_t none = std::numeric_limits<size_t>::max();
    const double barredWeight = std::numeric_limits<double>::infinity();

    // An edge on one side of one cell. Every inner edge has two of these,
    // walked in opposite directions; a border edge has one.
    struct Occurrence {
        size_t edge, cell;
        int side;
        size_t index;
    };

    struct Edge {
        size_t node[2] = { none, none };
        double ideal = 0.0;
        bool critical = false;
        size_t line = none; // the straight run of critical edges it belongs to
        size_t occurrence[2] = { none, none };
        size_t firstArc = none, lastArc = none;
        int firstEnd = 0, lastEnd = 0; // the ends of those arcs that are the edge's ends
    };

    struct Cell {
        std::vector<size_t> occurrences[4]; // per side, in walking order
        std::vector<size_t> junctions[4]; // the node at the start of each
    };

    struct NodeEntry {
        size_t edge;
        int end, ordinal;
    };

    class Quantizer {
    public:
        Quantizer(const TMeshGraph& graph, QuantizationReport& report)
            : m_graph(graph)
            , m_report(report)
        {
        }

        void run(bool dump)
        {
            if (!m_graph.complete) {
                m_report.failure = QuantizationReport::NotComplete;
                return;
            }
            if (!merge()) {
                m_report.failure = QuantizationReport::MergeFailed;
                return;
            }
            m_x.assign(m_edges.size(), 0);
            stageOne();
            m_report.energyOne = energy();
            m_report.impliedQuadsOne = impliedQuads();
            m_stageOne = m_x;
            if (m_report.failure == QuantizationReport::None)
                stageTwo();
            m_report.energyTwo = energy();
            m_report.impliedQuads = impliedQuads();
            for (size_t e = 0; e < m_edges.size(); ++e) {
                m_report.zeroEdges += m_x[e] == 0;
                m_report.largestRatio = std::max(m_report.largestRatio, (double)m_x[e] / m_edges[e].ideal);
            }
            countLoops();
            m_report.x = m_x;
            if (dump)
                writeDump();
        }

    private:
        bool mergeable(size_t n) const
        {
            const TMeshGraph::Node& node = m_graph.nodes[n];
            if (node.critical || node.entries.size() != 2)
                return false;
            const TMeshGraph::Node::Entry& a = node.entries[0];
            const TMeshGraph::Node::Entry& b = node.entries[1];
            if (a.ordinal < 0 || b.ordinal < 0 || std::abs(a.ordinal - b.ordinal) != 2)
                return false;
            if (node.cyclic && node.quarters != 4)
                return false;
            return m_graph.arcs[a.arc].critical == m_graph.arcs[b.arc].critical;
        }

        // The other arc at a two-armed node, and its end there.
        std::pair<size_t, int> beyond(size_t n, size_t arc, int end) const
        {
            const TMeshGraph::Node& node = m_graph.nodes[n];
            const TMeshGraph::Node::Entry& other
                = (node.entries[0].arc == arc && node.entries[0].end == end) ? node.entries[1] : node.entries[0];
            return { other.arc, other.end };
        }

        // Chains of arcs through two-armed straight nodes become one edge.
        bool merge()
        {
            const size_t arcs = m_graph.arcs.size();
            std::vector<size_t>& arcEdge = m_arcEdge;
            arcEdge.assign(arcs, none);
            for (size_t a0 = 0; a0 < arcs; ++a0) {
                if (arcEdge[a0] != none)
                    continue;
                size_t arc = a0;
                int in = 0;
                for (size_t steps = 0; mergeable(m_graph.arcs[arc].node[in]); ++steps) {
                    const std::pair<size_t, int> next = beyond(m_graph.arcs[arc].node[in], arc, in);
                    arc = next.first;
                    in = 1 - next.second;
                    if (steps > arcs || (arc == a0 && in == 0))
                        return false;
                }
                Edge edge;
                edge.node[0] = m_graph.arcs[arc].node[in];
                edge.firstArc = arc;
                edge.firstEnd = in;
                edge.critical = m_graph.arcs[arc].critical;
                const size_t index = m_edges.size();
                for (size_t steps = 0;; ++steps) {
                    if (steps > arcs)
                        return false;
                    arcEdge[arc] = index;
                    edge.ideal += m_graph.arcs[arc].length;
                    const size_t far = m_graph.arcs[arc].node[1 - in];
                    if (!mergeable(far)) {
                        edge.node[1] = far;
                        edge.lastArc = arc;
                        edge.lastEnd = 1 - in;
                        break;
                    }
                    const std::pair<size_t, int> next = beyond(far, arc, 1 - in);
                    arc = next.first;
                    in = next.second;
                }
                if (!(edge.ideal > 0.0))
                    return false;
                m_edges.push_back(edge);
            }
            m_entries.assign(m_graph.nodes.size(), {});
            for (size_t n = 0; n < m_graph.nodes.size(); ++n) {
                if (mergeable(n))
                    continue;
                for (const TMeshGraph::Node::Entry& entry : m_graph.nodes[n].entries) {
                    const size_t e = arcEdge[entry.arc];
                    const bool first = m_edges[e].firstArc == entry.arc && m_edges[e].firstEnd == entry.end;
                    m_entries[n].push_back({ e, first ? 0 : 1, entry.ordinal });
                }
                if (m_graph.nodes[n].critical && !m_graph.nodes[n].entries.empty())
                    m_critical.push_back(n);
            }
            for (const TMeshGraph::Cell& raw : m_graph.cells) {
                const size_t steps = raw.steps.size();
                size_t start = none;
                for (size_t i = 0; i < steps && start == none; ++i)
                    if (raw.steps[i].cornerAfter)
                        start = (i + 1) % steps;
                if (start == none)
                    return false;
                Cell cell;
                int side = 0;
                for (size_t i = 0; i < steps; ++i) {
                    const TMeshGraph::Cell::Step& step = raw.steps[(start + i) % steps];
                    const size_t from = m_graph.arcs[step.arc].node[step.direction];
                    if (i == 0 || !mergeable(from)) {
                        if (side > 3)
                            return false;
                        const size_t e = arcEdge[step.arc];
                        const size_t occurrence = m_occurrences.size();
                        m_occurrences.push_back({ e, m_cells.size(), side, cell.occurrences[side].size() });
                        cell.occurrences[side].push_back(occurrence);
                        cell.junctions[side].push_back(from);
                        if (m_edges[e].occurrence[0] == none)
                            m_edges[e].occurrence[0] = occurrence;
                        else if (m_edges[e].occurrence[1] == none)
                            m_edges[e].occurrence[1] = occurrence;
                        else
                            return false;
                    }
                    if (step.cornerAfter)
                        ++side;
                }
                if (side != 4)
                    return false;
                m_cells.push_back(cell);
            }
            for (const Edge& edge : m_edges)
                if (edge.occurrence[0] == none)
                    return false;
            // Straight continuations at four-armed nodes, and the lines of
            // critical edges they join.
            std::vector<size_t> parent(m_edges.size());
            std::iota(parent.begin(), parent.end(), 0);
            const auto find = [&](size_t e) {
                while (parent[e] != e)
                    e = parent[e] = parent[parent[e]];
                return e;
            };
            for (size_t n = 0; n < m_entries.size(); ++n) {
                const TMeshGraph::Node& node = m_graph.nodes[n];
                if (node.cyclic && node.quarters != 4)
                    continue;
                for (const NodeEntry& a : m_entries[n])
                    for (const NodeEntry& b : m_entries[n])
                        if (a.ordinal >= 0 && b.ordinal == a.ordinal + 2) {
                            m_straight[{ a.edge, a.end }] = { b.edge, b.end };
                            m_straight[{ b.edge, b.end }] = { a.edge, a.end };
                            if (m_edges[a.edge].critical && m_edges[b.edge].critical)
                                parent[find(a.edge)] = find(b.edge);
                        }
            }
            for (size_t e = 0; e < m_edges.size(); ++e) {
                m_edges[e].line = find(e);
                if (m_edges[e].critical) {
                    m_lineNodes.insert({ m_edges[e].line, m_edges[e].node[0] });
                    m_lineNodes.insert({ m_edges[e].line, m_edges[e].node[1] });
                    ++m_report.criticalEdges;
                }
            }
            m_junctionsOf.assign(m_graph.nodes.size(), {});
            for (size_t c = 0; c < m_cells.size(); ++c)
                for (int s = 0; s < 4; ++s)
                    for (size_t i = 0; i < m_cells[c].junctions[s].size(); ++i)
                        m_junctionsOf[m_cells[c].junctions[s][i]].push_back(m_cells[c].occurrences[s][i]);
            m_report.edges = m_edges.size();
            m_report.cells = m_cells.size();
            m_report.criticalNodes = m_critical.size();
            for (const Cell& cell : m_cells) {
                double width = 0.0, height = 0.0;
                for (size_t o : cell.occurrences[0])
                    width += m_edges[m_occurrences[o].edge].ideal;
                for (size_t o : cell.occurrences[1])
                    height += m_edges[m_occurrences[o].edge].ideal;
                m_report.idealQuads += width * height;
            }
            return true;
        }

        size_t twin(size_t occurrence) const
        {
            const Edge& edge = m_edges[m_occurrences[occurrence].edge];
            return edge.occurrence[0] == occurrence ? edge.occurrence[1] : edge.occurrence[0];
        }

        long sideLength(size_t cell, int side) const
        {
            long sum = 0;
            for (size_t o : m_cells[cell].occurrences[side])
                sum += m_x[m_occurrences[o].edge];
            return sum;
        }

        double energy() const
        {
            double sum = 0.0;
            for (size_t e = 0; e < m_edges.size(); ++e) {
                const double d = (double)m_x[e] / m_edges[e].ideal - 1.0;
                sum += d * d;
            }
            return sum;
        }

        double impliedQuads() const
        {
            double sum = 0.0;
            for (size_t c = 0; c < m_cells.size(); ++c)
                sum += (double)sideLength(c, 0) * (double)sideLength(c, 1);
            return sum;
        }

        // Section 6.2 of the paper. adding: d = ideal - x; else d = x - ideal.
        double weight(size_t e, bool adding) const
        {
            if (!adding && m_x[e] == 0)
                return barredWeight;
            const double eta = (double)m_edges.size();
            const double d = adding ? m_edges[e].ideal - (double)m_x[e] : (double)m_x[e] - m_edges[e].ideal;
            if (d >= 1.0)
                return 1.0 / (d + 1.0);
            if (d >= 0.0)
                return eta / (d + 1.0);
            return eta * eta * (1.0 - d);
        }

        // Cheapest runs from "inside the cell of `start`, having come in
        // through it" on through opposite sides: back to `start` (a
        // circuit) and out through a border edge. Costs count every edge
        // crossed, the start's included.
        struct Search {
            std::vector<double> distance;
            std::vector<size_t> previous;
            double circuitCost = barredWeight, borderCost = barredWeight;
            size_t circuitLast = none, borderLast = none, borderExit = none;
        };

        void search(size_t start, bool adding, const std::vector<char>& barred, Search* result) const
        {
            result->distance.assign(m_occurrences.size(), barredWeight);
            result->previous.assign(m_occurrences.size(), none);
            typedef std::pair<double, size_t> Item;
            std::priority_queue<Item, std::vector<Item>, std::greater<Item>> queue;
            result->distance[start] = weight(m_occurrences[start].edge, adding);
            if (result->distance[start] == barredWeight)
                return;
            queue.push({ result->distance[start], start });
            while (!queue.empty()) {
                const Item item = queue.top();
                queue.pop();
                const size_t here = item.second;
                if (item.first > result->distance[here])
                    continue;
                if (item.first >= (m_hasBorder ? std::max(result->circuitCost, result->borderCost) : result->circuitCost))
                    break;
                const Occurrence& in = m_occurrences[here];
                for (size_t out : m_cells[in.cell].occurrences[(in.side + 2) % 4]) {
                    const size_t e = m_occurrences[out].edge;
                    const size_t next = twin(out);
                    if (next == start) {
                        if (item.first < result->circuitCost) {
                            result->circuitCost = item.first;
                            result->circuitLast = here;
                        }
                        continue;
                    }
                    if (barred[e])
                        continue;
                    const double w = weight(e, adding);
                    if (w == barredWeight)
                        continue;
                    if (next == none) {
                        if (item.first + w < result->borderCost) {
                            result->borderCost = item.first + w;
                            result->borderLast = here;
                            result->borderExit = out;
                        }
                        continue;
                    }
                    if (item.first + w < result->distance[next]) {
                        result->distance[next] = item.first + w;
                        result->previous[next] = here;
                        queue.push({ item.first + w, next });
                    }
                }
            }
        }

        void collect(const Search& found, size_t last, std::map<size_t, long>* strip) const
        {
            for (size_t o = last; o != none; o = found.previous[o])
                ++(*strip)[m_occurrences[o].edge];
        }

        // The cheapest strip through an edge: a circuit, or with borders a
        // run from border to border. Empty when there is none.
        std::map<size_t, long> cheapestStrip(size_t e, bool adding, const std::vector<char>& barred) const
        {
            std::map<size_t, long> strip;
            const Edge& edge = m_edges[e];
            Search first;
            search(edge.occurrence[0], adding, barred, &first);
            if (edge.occurrence[1] == none) {
                if (first.borderLast != none) {
                    collect(first, first.borderLast, &strip);
                    ++strip[m_occurrences[first.borderExit].edge];
                }
                return strip;
            }
            double pathCost = barredWeight;
            Search second;
            if (m_hasBorder && first.borderLast != none) {
                search(edge.occurrence[1], adding, barred, &second);
                if (second.borderLast != none)
                    pathCost = first.borderCost + second.borderCost - weight(e, adding);
            }
            if (first.circuitLast != none && first.circuitCost <= pathCost) {
                collect(first, first.circuitLast, &strip);
            } else if (pathCost < barredWeight) {
                collect(first, first.borderLast, &strip);
                ++strip[m_occurrences[first.borderExit].edge];
                collect(second, second.borderLast, &strip);
                ++strip[m_occurrences[second.borderExit].edge];
                --strip[e]; // counted from both sides
            }
            return strip;
        }

        // M2: a strip that would take an edge below zero is searched again
        // with that edge barred.
        std::map<size_t, long> usableStrip(size_t e, bool adding)
        {
            std::vector<char> barred(m_edges.size(), 0);
            bool refused = false;
            for (size_t rounds = 0; rounds <= m_edges.size(); ++rounds) {
                std::map<size_t, long> strip = cheapestStrip(e, adding, barred);
                if (strip.empty() || adding)
                    return strip;
                size_t below = none;
                for (const auto& item : strip)
                    if (m_x[item.first] - item.second < 0)
                        below = item.first;
                if (below == none) {
                    m_report.twiceRecovered += refused;
                    return strip;
                }
                if (!refused)
                    ++m_report.twiceRefused;
                refused = true;
                if (below == e)
                    break;
                barred[below] = 1;
            }
            return {};
        }

        void apply(const std::map<size_t, long>& strip, long sign)
        {
            for (const auto& item : strip)
                m_x[item.first] += sign * item.second;
        }

        void stageOne()
        {
            for (const Edge& edge : m_edges)
                m_hasBorder = m_hasBorder || edge.occurrence[1] == none;
            const std::vector<char> barred(m_edges.size(), 0);
            for (;;) {
                size_t chosen = none;
                double least = barredWeight;
                for (size_t e = 0; e < m_edges.size(); ++e)
                    if (m_x[e] == 0 && !m_stuck.count(e) && weight(e, true) < least) {
                        least = weight(e, true);
                        chosen = e;
                    }
                if (chosen == none)
                    break;
                const std::map<size_t, long> strip = cheapestStrip(chosen, true, barred);
                if (strip.empty()) {
                    m_stuck.insert(chosen);
                    continue;
                }
                apply(strip, 1);
                ++m_report.stageOneSteps;
            }
            for (size_t e = 0; e < m_edges.size(); ++e)
                m_report.stageOneZeros += m_x[e] == 0;
            if (m_report.stageOneZeros > 0)
                m_report.failure = QuantizationReport::StageOneStuck;
        }

        void stageTwo()
        {
            const size_t cap = 200 * m_edges.size();
            for (;;) {
                std::vector<std::tuple<double, size_t, bool>> candidates;
                for (size_t e = 0; e < m_edges.size(); ++e)
                    for (int adding = 0; adding < 2; ++adding) {
                        const double w = weight(e, adding != 0);
                        if (w < barredWeight)
                            candidates.emplace_back(w, e, adding != 0);
                    }
                std::sort(candidates.begin(), candidates.end());
                const double before = energy();
                bool improved = false;
                for (const auto& candidate : candidates) {
                    const size_t e = std::get<1>(candidate);
                    const bool adding = std::get<2>(candidate);
                    const std::map<size_t, long> strip = usableStrip(e, adding);
                    if (strip.empty()) {
                        ++m_report.noStrip;
                        continue;
                    }
                    apply(strip, adding ? 1 : -1);
                    if (!(energy() < before * (1.0 - 1e-12))) {
                        ++m_report.refusedWorse;
                        apply(strip, adding ? -1 : 1);
                        continue;
                    }
                    if (!valid()) {
                        ++m_report.refusedInvalid;
                        apply(strip, adding ? -1 : 1);
                        continue;
                    }
                    improved = true;
                    ++m_report.kept;
                    break;
                }
                if (!improved)
                    break;
                if (m_report.kept >= cap) {
                    m_report.failure = QuantizationReport::Capped;
                    break;
                }
            }
        }

    public:
        // Section 5.2 of the paper, cell by cell: around every critical
        // point the cells that contain it in the current numbers are
        // collected by crossing every edge the point lies on. Invalid when
        // another critical point sits on the point, or an edge of a
        // critical line the start is not on runs through it. Plus M1.
        bool valid() const
        {
            for (size_t start : m_critical) {
                std::set<std::tuple<size_t, long, long>> seen;
                std::vector<std::tuple<size_t, long, long>> stack;
                const auto place = [&](size_t occurrence, long along) {
                    const Occurrence& o = m_occurrences[occurrence];
                    const long width = sideLength(o.cell, 0), height = sideLength(o.cell, 1);
                    long before = 0;
                    for (size_t i = 0; i < o.index; ++i)
                        before += m_x[m_occurrences[m_cells[o.cell].occurrences[o.side][i]].edge];
                    const long q = before + along;
                    const long x = o.side == 0 ? q : (o.side == 1 ? width : (o.side == 2 ? width - q : 0));
                    const long y = o.side == 0 ? 0 : (o.side == 1 ? q : (o.side == 2 ? height : height - q));
                    if (seen.insert(std::make_tuple(o.cell, x, y)).second)
                        stack.emplace_back(o.cell, x, y);
                };
                for (size_t occurrence : m_junctionsOf[start])
                    place(occurrence, 0);
                while (!stack.empty()) {
                    const std::tuple<size_t, long, long> state = stack.back();
                    stack.pop_back();
                    const size_t c = std::get<0>(state);
                    const long px = std::get<1>(state), py = std::get<2>(state);
                    const long width = sideLength(c, 0), height = sideLength(c, 1);
                    size_t criticalHere = 0;
                    for (int side = 0; side < 4; ++side) {
                        const bool on = side == 0 ? py == 0 : (side == 1 ? px == width : (side == 2 ? py == height : px == 0));
                        if (!on)
                            continue;
                        const long q = side == 0 ? px : (side == 1 ? py : (side == 2 ? width - px : height - py));
                        long from = 0;
                        for (size_t i = 0; i < m_cells[c].occurrences[side].size(); ++i) {
                            const size_t occurrence = m_cells[c].occurrences[side][i];
                            const size_t e = m_occurrences[occurrence].edge;
                            const long to = from + m_x[e];
                            if (q == from) {
                                const size_t node = m_cells[c].junctions[side][i];
                                if (m_graph.nodes[node].critical) {
                                    if (node != start)
                                        return false;
                                    ++criticalHere;
                                }
                            }
                            if (from <= q && q <= to) {
                                if (m_edges[e].critical && !m_lineNodes.count({ m_edges[e].line, start }))
                                    return false;
                                const size_t other = twin(occurrence);
                                if (other != none)
                                    place(other, m_x[e] - (q - from));
                            }
                            from = to;
                        }
                    }
                    if (criticalHere > 1)
                        return false;
                }
                // M1: straight on through zero edges.
                for (const NodeEntry& entry : m_entries[start]) {
                    size_t e = entry.edge;
                    int end = entry.end;
                    for (size_t steps = 0; steps <= m_edges.size() && m_x[e] == 0; ++steps) {
                        const size_t far = m_edges[e].node[1 - end];
                        if (m_graph.nodes[far].critical)
                            return false;
                        const auto onward = m_straight.find({ e, 1 - end });
                        if (onward == m_straight.end())
                            break;
                        e = onward->second.first;
                        end = onward->second.second;
                    }
                }
            }
            return true;
        }

    private:
        // Closed straight loops and their lengths (reported, no line).
        void countLoops()
        {
            std::set<std::pair<size_t, int>> seen;
            for (size_t e0 = 0; e0 < m_edges.size(); ++e0)
                for (int end0 = 0; end0 < 2; ++end0) {
                    if (seen.count({ e0, end0 }))
                        continue;
                    std::vector<std::pair<size_t, int>> run;
                    size_t e = e0;
                    int end = end0;
                    bool closed = false;
                    long length = 0;
                    for (size_t steps = 0; steps <= m_edges.size(); ++steps) {
                        run.push_back({ e, end });
                        length += m_x[e];
                        const auto onward = m_straight.find({ e, 1 - end });
                        if (onward == m_straight.end())
                            break;
                        e = onward->second.first;
                        end = onward->second.second;
                        if (e == e0 && end == end0) {
                            closed = true;
                            break;
                        }
                    }
                    if (!closed)
                        continue;
                    for (const auto& item : run) {
                        seen.insert(item);
                        seen.insert({ item.first, 1 - item.second });
                    }
                    ++m_report.loops;
                    m_report.loopsUnderThree += length < 3;
                }
        }

        void writeDump()
        {
            std::ostringstream out;
            out.precision(17);
            out << "{\"nodes\":{";
            bool first = true;
            for (size_t n = 0; n < m_entries.size(); ++n) {
                if (m_entries[n].empty())
                    continue;
                const TMeshGraph::Node& node = m_graph.nodes[n];
                out << (first ? "" : ",") << "\"" << n << "\":[" << (node.critical ? 1 : 0) << "," << node.quarters << ","
                    << (node.cyclic ? 1 : 0) << ",[";
                for (size_t i = 0; i < m_entries[n].size(); ++i)
                    out << (i ? "," : "") << "[" << m_entries[n][i].edge << "," << m_entries[n][i].end << ","
                        << m_entries[n][i].ordinal << "]";
                out << "]]";
                first = false;
            }
            out << "},\"edges\":[";
            for (size_t e = 0; e < m_edges.size(); ++e)
                out << (e ? "," : "") << "[" << m_edges[e].node[0] << "," << m_edges[e].node[1] << "," << m_edges[e].ideal << ","
                    << (m_edges[e].critical ? 1 : 0) << "," << m_edges[e].line << "," << m_stageOne[e] << "," << m_x[e] << "]";
            out << "],\"cells\":[";
            for (size_t c = 0; c < m_cells.size(); ++c) {
                out << (c ? "," : "") << "[";
                for (int side = 0; side < 4; ++side) {
                    out << (side ? "," : "") << "[[";
                    for (size_t i = 0; i < m_cells[c].occurrences[side].size(); ++i)
                        out << (i ? "," : "") << m_occurrences[m_cells[c].occurrences[side][i]].edge;
                    out << "],[";
                    for (size_t i = 0; i < m_cells[c].junctions[side].size(); ++i)
                        out << (i ? "," : "") << m_cells[c].junctions[side][i];
                    out << "]]";
                }
                out << "]";
            }
            // Per arc of part B's graph the edge it was merged into (research, part D).
            out << "],\"arcs\":[";
            for (size_t a = 0; a < m_arcEdge.size(); ++a)
                out << (a ? "," : "") << (m_arcEdge[a] == none ? -1 : (long)m_arcEdge[a]);
            out << "]}";
            m_report.dump = out.str();
        }

        const TMeshGraph& m_graph;
        QuantizationReport& m_report;
        std::vector<Edge> m_edges;
        std::vector<size_t> m_arcEdge;
        std::vector<Cell> m_cells;
        std::vector<Occurrence> m_occurrences;
        std::vector<std::vector<NodeEntry>> m_entries; // per node that is kept
        std::vector<size_t> m_critical;
        std::vector<std::vector<size_t>> m_junctionsOf; // per node: the occurrences that start at it
        std::map<std::pair<size_t, int>, std::pair<size_t, int>> m_straight; // (edge, end) -> the edge straight on
        std::set<std::pair<size_t, size_t>> m_lineNodes; // (line, node on it)
        std::set<size_t> m_stuck;
        std::vector<long> m_x, m_stageOne;
        bool m_hasBorder = false;
    };
}

QuantizationReport quantizeTMesh(const TMeshGraph& graph, bool dump)
{
    const auto start = std::chrono::steady_clock::now();
    QuantizationReport report;
    Quantizer quantizer(graph, report);
    quantizer.run(dump);
    report.seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    return report;
}

}
