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
#include <AutoRemesher/GuideReport>
#include <AutoRemesher/Vector3>
#include <algorithm>
#include <cmath>
#include <unordered_map>
#include <unordered_set>

namespace AutoRemesher {

namespace {

    // Guide and output edges are sampled this often, in h.
    const double SampleStep = 0.1;
    // An output vertex or edge is on a guide within this distance, in h
    // (as tools/bench/guides_report.py).
    const double Tolerance = 0.5;
    // An edge loop traced along a guide goes on while its next vertex is
    // within this distance, in h: a loop that turns off the guide is about
    // one h away after one edge, while a loop along it wavers by less.
    const double Reach = 0.75;
    // A loop is started on an output edge within 45 degrees of the guide's
    // direction.
    const double SeedCosine = 0.7071067811865476;

    uint64_t key(uint32_t a, uint32_t b)
    {
        return ((uint64_t)a << 32) | (uint64_t)b;
    }

    uint64_t undirected(uint32_t a, uint32_t b)
    {
        return a < b ? key(a, b) : key(b, a);
    }

    Vector3 at(const std::vector<double>& positions, size_t vertex)
    {
        return Vector3(positions[3 * vertex], positions[3 * vertex + 1], positions[3 * vertex + 2]);
    }

    // The output mesh as needed here: edges, valences, and the edge loop
    // step (the edge opposite the incoming one at a valence-4 vertex).
    struct Output {
        const RemeshMesh& mesh;
        std::vector<Vector3> positions;
        // Directed edge a -> b to the vertex after b in its face.
        std::unordered_map<uint64_t, uint32_t> next;
        std::vector<std::pair<uint32_t, uint32_t>> edges;
        std::vector<uint32_t> valence;
        // The edges of each vertex: edgesOf[edgeStart[v] .. edgeStart[v + 1]).
        std::vector<size_t> edgeStart;
        std::vector<size_t> edgesOf;
        double h = 0.0;

        explicit Output(const RemeshMesh& mesh_)
            : mesh(mesh_)
        {
            const size_t vertexCount = mesh.positions.size() / 3;
            positions.reserve(vertexCount);
            for (size_t v = 0; v < vertexCount; ++v)
                positions.push_back(at(mesh.positions, v));
            std::unordered_set<uint64_t> seen;
            size_t offset = 0;
            for (const uint32_t size : mesh.faceSizes) {
                for (uint32_t i = 0; i < size; ++i) {
                    const uint32_t a = mesh.faceIndices[offset + i];
                    const uint32_t b = mesh.faceIndices[offset + (i + 1) % size];
                    const uint32_t c = mesh.faceIndices[offset + (i + 2) % size];
                    next[key(a, b)] = c;
                    if (a != b && seen.insert(undirected(a, b)).second)
                        edges.emplace_back(a, b);
                }
                offset += size;
            }
            valence.assign(vertexCount, 0);
            std::vector<double> lengths;
            lengths.reserve(edges.size());
            for (const auto& edge : edges) {
                ++valence[edge.first];
                ++valence[edge.second];
                lengths.push_back((positions[edge.first] - positions[edge.second]).length());
            }
            edgeStart.assign(vertexCount + 1, 0);
            for (size_t v = 0; v < vertexCount; ++v)
                edgeStart[v + 1] = edgeStart[v] + valence[v];
            edgesOf.resize(edgeStart[vertexCount]);
            std::vector<size_t> filled(edgeStart.begin(), edgeStart.end() - 1);
            for (size_t e = 0; e < edges.size(); ++e) {
                edgesOf[filled[edges[e].first]++] = e;
                edgesOf[filled[edges[e].second]++] = e;
            }
            if (!lengths.empty()) {
                std::nth_element(lengths.begin(), lengths.begin() + lengths.size() / 2, lengths.end());
                h = lengths[lengths.size() / 2];
            }
        }

        // The neighbour of v after w around v (counterclockwise in the faces'
        // order), or -1 at a border.
        int64_t rotate(uint32_t v, uint32_t w) const
        {
            // The face with the directed edge w -> v continues v -> next.
            const auto it = next.find(key(w, v));
            return next.end() == it ? -1 : (int64_t)it->second;
        }

        // Where an edge loop coming from `previous` goes on at v, or -1:
        // only through an interior vertex with exactly four edges.
        int64_t opposite(uint32_t previous, uint32_t v) const
        {
            uint32_t fan[4] = { previous, 0, 0, 0 };
            uint32_t w = previous;
            for (int i = 1; i <= 4; ++i) {
                const int64_t r = rotate(v, w);
                if (r < 0)
                    return -1;
                w = (uint32_t)r;
                if (4 == i)
                    return w == previous && fan[2] != previous && fan[1] != fan[3] ? (int64_t)fan[2] : -1;
                if (w == previous)
                    return -1;
                fan[i] = w;
            }
            return -1;
        }
    };

    // Points of a polyline in cells of `cell`, for "which points lie within
    // `cell` of p".
    class Grid {
    public:
        Grid(const std::vector<Vector3>& points, double cell)
            : m_points(points)
            , m_cell(cell)
        {
            for (size_t i = 0; i < points.size(); ++i)
                m_cells[cellKey(points[i], 0, 0, 0)].push_back(i);
        }

        // The nearest point within `cell` of p, or -1.
        int64_t nearest(const Vector3& p) const
        {
            int64_t best = -1;
            double bestDistance2 = m_cell * m_cell;
            forNear(p, [&](size_t i, double distance2) {
                if (distance2 <= bestDistance2) {
                    bestDistance2 = distance2;
                    best = (int64_t)i;
                }
            });
            return best;
        }

        template <typename Visit>
        void forNear(const Vector3& p, Visit visit) const
        {
            const double limit2 = m_cell * m_cell;
            for (int dx = -1; dx <= 1; ++dx) {
                for (int dy = -1; dy <= 1; ++dy) {
                    for (int dz = -1; dz <= 1; ++dz) {
                        const auto it = m_cells.find(cellKey(p, dx, dy, dz));
                        if (m_cells.end() == it)
                            continue;
                        for (const size_t i : it->second) {
                            const double distance2 = (m_points[i] - p).lengthSquared();
                            if (distance2 <= limit2)
                                visit(i, distance2);
                        }
                    }
                }
            }
        }

    private:
        uint64_t cellKey(const Vector3& p, int dx, int dy, int dz) const
        {
            const auto coordinate = [&](double value, int d) {
                return (uint64_t)((int64_t)std::floor(value / m_cell) + d) & 0x1fffff;
            };
            return (coordinate(p.x(), dx) << 42) | (coordinate(p.y(), dy) << 21) | coordinate(p.z(), dz);
        }

        const std::vector<Vector3>& m_points;
        double m_cell;
        std::unordered_map<uint64_t, std::vector<size_t>> m_cells;
    };

    struct Chain {
        std::vector<uint32_t> vertices;
        bool loop = false;
    };

    // The guide edges split into chains at ends and crossings (vertices
    // without exactly two guide edges); a component without any is a loop.
    std::vector<Chain> guideChains(size_t vertexCount, const std::vector<uint32_t>& guideEdges)
    {
        std::unordered_map<uint32_t, std::vector<uint32_t>> neighbours;
        std::unordered_set<uint64_t> unique;
        for (size_t i = 0; i + 1 < guideEdges.size(); i += 2) {
            const uint32_t a = guideEdges[i], b = guideEdges[i + 1];
            if (a == b || a >= vertexCount || b >= vertexCount || !unique.insert(undirected(a, b)).second)
                continue;
            neighbours[a].push_back(b);
            neighbours[b].push_back(a);
        }
        std::vector<uint32_t> order;
        for (const auto& it : neighbours)
            order.push_back(it.first);
        std::sort(order.begin(), order.end());
        std::unordered_set<uint64_t> used;
        std::vector<Chain> chains;
        const auto walk = [&](uint32_t start, uint32_t second) {
            Chain chain;
            chain.vertices.push_back(start);
            uint32_t previous = start, current = second;
            used.insert(undirected(start, second));
            while (true) {
                chain.vertices.push_back(current);
                const auto& around = neighbours[current];
                if (2 != around.size())
                    break;
                const uint32_t following = around[0] == previous ? around[1] : around[0];
                if (!used.insert(undirected(current, following)).second)
                    break;
                previous = current;
                current = following;
            }
            return chain;
        };
        for (const uint32_t v : order) {
            if (2 == neighbours[v].size())
                continue;
            for (const uint32_t w : neighbours[v]) {
                if (!used.count(undirected(v, w)))
                    chains.push_back(walk(v, w));
            }
        }
        for (const uint32_t v : order) {
            const auto& around = neighbours[v];
            if (2 != around.size() || used.count(undirected(v, around[0])))
                continue;
            Chain chain = walk(v, around[0]);
            // The walk came back to v: drop the repeated vertex.
            chain.vertices.pop_back();
            chain.loop = true;
            chains.push_back(std::move(chain));
        }
        return chains;
    }

    // The chain sampled every `step` and averaged over arc length h (a path
    // of input edges zigzags by up to half an input edge, which no output
    // loop at a coarser h follows): samples and their arc positions.
    void sampleChain(const std::vector<Vector3>& points, bool loop, double step, double h,
        std::vector<Vector3>* samples, double* length)
    {
        std::vector<Vector3> raw;
        std::vector<Vector3> polyline = points;
        if (loop)
            polyline.push_back(points.front());
        raw.push_back(polyline.front());
        *length = 0.0;
        for (size_t i = 1; i < polyline.size(); ++i) {
            const Vector3 a = polyline[i - 1], b = polyline[i];
            const double span = (b - a).length();
            *length += span;
            const int n = std::max(1, (int)std::ceil(span / step));
            for (int k = 1; k <= n; ++k)
                raw.push_back(a + (b - a) * ((double)k / n));
        }
        if (loop && raw.size() > 1)
            raw.pop_back();
        const int half = std::max(0, (int)std::lround(0.5 * h / step));
        const int count = (int)raw.size();
        samples->resize(raw.size());
        for (int i = 0; i < count; ++i) {
            // Open chains keep their ends: the window shrinks to stay inside.
            const int reach = loop ? std::min(half, (count - 1) / 2) : std::min(half, std::min(i, count - 1 - i));
            Vector3 sum;
            for (int d = -reach; d <= reach; ++d)
                sum = sum + raw[((i + d) % count + count) % count];
            (*samples)[i] = sum / (double)(2 * reach + 1);
        }
    }

    struct Candidate {
        double arc;
        Vector3 position;
        GuideBreak::Kind kind;
    };

    int rank(GuideBreak::Kind kind)
    {
        return GuideBreak::Kind::Pole == kind ? 0 : (GuideBreak::Kind::Turn == kind ? 1 : 2);
    }

    GuideResult measureChain(const Output& output, const std::vector<Vector3>& points, bool loop, double h,
        double* alongEdgeLength)
    {
        GuideResult result;
        result.loop = loop;
        result.inputEdgeCount = loop ? points.size() : points.size() - 1;
        const double step = SampleStep * h, tolerance = Tolerance * h, reach = Reach * h;
        std::vector<Vector3> samples;
        double length = 0.0;
        sampleChain(points, loop, step, h, &samples, &length);
        result.lengthQuads = length / h;
        const size_t count = samples.size();
        const double sampleArc = count > 1 ? length / (double)(loop ? count : count - 1) : 0.0;
        // The direction over h / 2 either way: between neighbouring samples
        // what is left of the zigzag still turns it by tens of degrees.
        std::vector<Vector3> tangents(count);
        const size_t span = std::max<size_t>(1, (size_t)std::lround(0.5 * h / step));
        for (size_t i = 0; i < count; ++i) {
            const size_t before = loop ? (i + count - span % count) % count : (i > span ? i - span : 0);
            const size_t after = loop ? (i + span) % count : std::min(i + span, count - 1);
            tangents[i] = (samples[after] - samples[before]).normalized();
        }
        const Grid near(samples, tolerance);
        const Grid around(samples, reach);
        const auto alongCosine = [&](const Vector3& a, const Vector3& b, size_t sample) {
            return std::abs(Vector3::dotProduct((b - a).normalized(), tangents[sample]));
        };

        // Output vertices near the guide (within `reach`), with their nearest
        // sample; poles within `tolerance`.
        Vector3 low = samples.front(), high = samples.front();
        for (const Vector3& p : samples) {
            for (size_t k = 0; k < 3; ++k) {
                low[k] = std::min(low[k], p[k] - reach);
                high[k] = std::max(high[k], p[k] + reach);
            }
        }
        std::unordered_map<uint32_t, size_t> nearby;
        for (size_t v = 0; v < output.positions.size(); ++v) {
            const Vector3& p = output.positions[v];
            if (p.x() < low.x() || p.y() < low.y() || p.z() < low.z() || p.x() > high.x() || p.y() > high.y()
                || p.z() > high.z())
                continue;
            const int64_t nearest = around.nearest(p);
            if (nearest < 0)
                continue;
            nearby[(uint32_t)v] = (size_t)nearest;
            if (4 != output.valence[v] && (samples[(size_t)nearest] - p).lengthSquared() <= tolerance * tolerance)
                ++result.poleCount;
        }

        // Seeds: output edges on the guide (both ends and the middle within
        // `tolerance`, within 45 degrees of its direction).
        std::vector<uint64_t> seeds;
        std::vector<double> seedLengths;
        for (const auto& it : nearby) {
            for (size_t k = output.edgeStart[it.first]; k < output.edgeStart[it.first + 1]; ++k) {
                const auto& edge = output.edges[output.edgesOf[k]];
                // Each edge once, from its first vertex.
                if (edge.first != it.first || !nearby.count(edge.second))
                    continue;
                const Vector3 a = output.positions[edge.first], b = output.positions[edge.second];
                if (near.nearest(a) < 0 || near.nearest(b) < 0)
                    continue;
                const int64_t middle = near.nearest((a + b) * 0.5);
                if (middle < 0 || alongCosine(a, b, (size_t)middle) < SeedCosine)
                    continue;
                seeds.push_back(undirected(edge.first, edge.second));
                seedLengths.push_back((b - a).length());
            }
        }
        // The followed share: guide samples within `tolerance` of a seed.
        std::vector<char> covered(count, 0);
        for (const uint64_t seed : seeds) {
            const Vector3 a = output.positions[(uint32_t)(seed >> 32)];
            const Vector3 b = output.positions[(uint32_t)(seed & 0xffffffffu)];
            const int n = std::max(1, (int)std::ceil((b - a).length() / step));
            for (int k = 0; k <= n; ++k)
                near.forNear(a + (b - a) * ((double)k / n), [&](size_t s, double) { covered[s] = 1; });
        }
        if (!seedLengths.empty()) {
            std::nth_element(seedLengths.begin(), seedLengths.begin() + seedLengths.size() / 2, seedLengths.end());
            *alongEdgeLength = seedLengths[seedLengths.size() / 2];
        }
        std::sort(seeds.begin(), seeds.end());

        // Runs: from each seed, the edge loop (Alt+click) both ways for as
        // long as it stays along the guide, each next vertex within `reach`.
        // A loop that turns off the guide or drifts away from it ends there.
        // No angle test: a loop along a guide can take a short edge across
        // it (up to 74 degrees on the guides set) and go on along it.
        struct Run {
            std::vector<uint32_t> vertices;
            bool closed = false;
        };
        const auto stays = [&](uint32_t, uint32_t w) { return nearby.count(w) > 0; };
        std::vector<Run> runs;
        std::unordered_set<uint64_t> visited;
        for (const uint64_t start : seeds) {
            if (visited.count(start))
                continue;
            Run run;
            std::vector<uint32_t> chain = { (uint32_t)(start >> 32), (uint32_t)(start & 0xffffffffu) };
            std::unordered_set<uint64_t> own = { start };
            visited.insert(start);
            for (int direction = 0; direction < 2 && !run.closed; ++direction) {
                if (1 == direction)
                    std::reverse(chain.begin(), chain.end());
                while (true) {
                    const int64_t w = output.opposite(chain[chain.size() - 2], chain.back());
                    if (w < 0 || !stays(chain.back(), (uint32_t)w))
                        break;
                    const uint64_t edge = undirected(chain.back(), (uint32_t)w);
                    if (own.count(edge)) {
                        run.closed = true;
                        break;
                    }
                    // The loop step and the test are the same both ways, so
                    // a loop never reaches another run's edge; stop if it
                    // does (a mesh that is not manifold).
                    if (!visited.insert(edge).second)
                        break;
                    own.insert(edge);
                    chain.push_back((uint32_t)w);
                }
            }
            if (run.closed && chain.size() > 2 && chain.back() == chain.front())
                chain.pop_back();
            run.vertices = std::move(chain);
            runs.push_back(std::move(run));
        }

        // The guide samples each run covers, within `reach` (as far as a
        // run may stray): for the unbroken test and for gaps.
        std::vector<char> touched(count, 0);
        size_t bestRunCover = 0;
        for (const Run& run : runs) {
            std::vector<char> mine(count, 0);
            const size_t edgeCount = run.closed ? run.vertices.size() : run.vertices.size() - 1;
            for (size_t i = 0; i < edgeCount; ++i) {
                const Vector3 a = output.positions[run.vertices[i]];
                const Vector3 b = output.positions[run.vertices[(i + 1) % run.vertices.size()]];
                const int n = std::max(1, (int)std::ceil((b - a).length() / step));
                for (int k = 0; k <= n; ++k) {
                    const Vector3 p = a + (b - a) * ((double)k / n);
                    around.forNear(p, [&](size_t s, double) { mine[s] = 1; });
                }
            }
            for (size_t s = 0; s < count; ++s)
                touched[s] |= mine[s];
            size_t cover = 0;
            for (size_t s = 0; s < count; ++s)
                cover += mine[s];
            if (run.closed || !loop)
                bestRunCover = std::max(bestRunCover, cover);
        }
        size_t coveredCount = 0;
        for (const char c : covered)
            coveredCount += c;
        result.followedShare = count > 0 ? (double)coveredCount / (double)count : 0.0;
        result.unbroken = count > 0 && (double)bestRunCover >= GuideUnbrokenShare * (double)count;
        if (result.unbroken)
            return result;

        // Where the loops along the guide stop: run ends (an open guide's own
        // ends excepted) and stretches of at least h / 2 no run comes near.
        std::vector<Candidate> candidates;
        const auto nearEnd = [&](double arc) { return !loop && (arc < h || arc > length - h); };
        for (const Run& run : runs) {
            if (run.closed)
                continue;
            for (int end = 0; end < 2; ++end) {
                const uint32_t v = 0 == end ? run.vertices.front() : run.vertices.back();
                const uint32_t previous = 0 == end ? run.vertices[1] : run.vertices[run.vertices.size() - 2];
                const double arc = (double)nearby[v] * sampleArc;
                if (nearEnd(arc))
                    continue;
                const bool regular = 4 == output.valence[v] && output.opposite(previous, v) >= 0;
                candidates.push_back(
                    { arc, output.positions[v], regular ? GuideBreak::Kind::Turn : GuideBreak::Kind::Pole });
            }
        }
        const size_t minimumGap = std::max<size_t>(1, (size_t)std::lround(0.5 * h / step));
        size_t first = 0;
        if (loop) {
            // Start the scan at a touched sample, so no stretch wraps.
            while (first < count && !touched[first])
                ++first;
        }
        if (first == count) {
            candidates.push_back({ 0.0, samples.front(), GuideBreak::Kind::Gap });
        } else {
            for (size_t i = 0; i < count;) {
                if (touched[(first + i) % count]) {
                    ++i;
                    continue;
                }
                size_t j = i;
                while (j < count && !touched[(first + j) % count])
                    ++j;
                const size_t middle = (first + (i + j) / 2) % count;
                const bool atEnds = !loop && (0 == i || j == count);
                if (j - i >= minimumGap && !atEnds)
                    candidates.push_back({ (double)middle * sampleArc, samples[middle], GuideBreak::Kind::Gap });
                i = j;
            }
        }
        std::sort(candidates.begin(), candidates.end(),
            [](const Candidate& a, const Candidate& b) { return a.arc < b.arc; });
        // Merge stops within one h of each other along the guide; a place
        // that is a pole anywhere is a pole.
        std::vector<std::vector<Candidate>> places;
        for (const Candidate& candidate : candidates) {
            if (places.empty() || candidate.arc - places.back().back().arc > h)
                places.emplace_back();
            places.back().push_back(candidate);
        }
        if (loop && places.size() > 1 && places.front().front().arc + length - places.back().back().arc <= h) {
            places.front().insert(places.front().end(), places.back().begin(), places.back().end());
            places.pop_back();
        }
        for (const auto& place : places) {
            const Candidate* best = &place.front();
            for (const Candidate& candidate : place) {
                if (rank(candidate.kind) < rank(best->kind))
                    best = &candidate;
            }
            GuideBreak stop;
            stop.kind = best->kind;
            for (size_t k = 0; k < 3; ++k)
                stop.position[k] = best->position[k];
            result.breaks.push_back(stop);
        }
        if (result.breaks.empty()) {
            // Followed, but by no single loop (two rows overlapping, or a
            // closed loop that misses more than 5 % of the guide).
            GuideBreak stop;
            stop.kind = GuideBreak::Kind::Gap;
            size_t s = 0;
            while (s + 1 < count && covered[s])
                ++s;
            for (size_t k = 0; k < 3; ++k)
                stop.position[k] = samples[s][k];
            result.breaks.push_back(stop);
        }
        return result;
    }

}

std::vector<GuideResult> measureGuides(const std::vector<double>& inputPositions,
    const std::vector<uint32_t>& guideEdges, const RemeshMesh& mesh)
{
    std::vector<GuideResult> results;
    if (guideEdges.empty() || mesh.faceSizes.empty())
        return results;
    const Output output(mesh);
    if (!(output.h > 0.0))
        return results;
    for (const Chain& chain : guideChains(inputPositions.size() / 3, guideEdges)) {
        std::vector<Vector3> points;
        points.reserve(chain.vertices.size());
        for (const uint32_t v : chain.vertices)
            points.push_back(at(inputPositions, v));
        // Measured with the output's median edge first, then again with the
        // median edge along this guide when that differs by more than 10 %
        // (adaptive density: quads near a guide can be much larger or
        // smaller than the median).
        double local = 0.0;
        GuideResult result = measureChain(output, points, chain.loop, output.h, &local);
        if (local > 0.0 && std::abs(local / output.h - 1.0) > 0.1) {
            double unused = 0.0;
            result = measureChain(output, points, chain.loop, local, &unused);
        }
        results.push_back(std::move(result));
    }
    return results;
}

}
