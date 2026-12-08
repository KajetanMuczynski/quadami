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
#include <AutoRemesher/SurfaceMesh>
#include <AutoRemesher/TMesh>

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <fstream>
#include <limits>
#include <map>
#include <queue>
#include <sstream>
#include <tuple>

namespace AutoRemesher {
namespace {

    using I = std::int64_t;
    const size_t npos = SurfaceMesh::npos;
    const I never = std::numeric_limits<I>::max();

    struct P2 {
        I x = 0, y = 0;
    };
    P2 operator+(P2 a, P2 b) { return { a.x + b.x, a.y + b.y }; }
    P2 operator-(P2 a, P2 b) { return { a.x - b.x, a.y - b.y }; }
    bool operator==(P2 a, P2 b) { return a.x == b.x && a.y == b.y; }
    I cross(P2 a, P2 b) { return a.x * b.y - a.y * b.x; }
    I dot(P2 a, P2 b) { return a.x * b.x + a.y * b.y; }
    // r quarter turns counter-clockwise.
    P2 rot(P2 p, int r)
    {
        switch (((r % 4) + 4) % 4) {
        case 1:
            return { -p.y, p.x };
        case 2:
            return { -p.x, -p.y };
        case 3:
            return { p.y, -p.x };
        default:
            return p;
        }
    }
    const P2 axisDirection[4] = { { 1, 0 }, { 0, 1 }, { -1, 0 }, { 0, -1 } };
    int directionIndex(P2 d)
    {
        for (int k = 0; k < 4; ++k)
            if (axisDirection[k] == d)
                return k;
        return -1;
    }
    int sign(I v) { return v > 0 ? 1 : (v < 0 ? -1 : 0); }
    I floorDivide(I a, I b) // b > 0
    {
        I q = a / b;
        if ((a % b != 0) && (a < 0))
            --q;
        return q;
    }

    // One corner of a vertex's fan with one direction out of the vertex:
    // slot 0..3 a map direction (along the corner's first edge or strictly
    // inside the corner), 4 the corner's first edge when it is not on a map
    // line, 5 the last edge of an open fan. ordinal counts the map
    // directions around the vertex counter-clockwise, -1 for an edge that
    // is on none.
    struct Slot {
        size_t corner;
        int slot;
        int ordinal;
        bool inside;
    };

    struct Fan {
        std::vector<size_t> corners;
        std::vector<int> turns; // direction in the first corner's chart = rot(direction here, turns)
        bool closed = false;
    };

    enum VertexClass { Free,
        LineInterior,
        NodeVertex };

    struct Trace {
        size_t vertex = 0, startCorner = 0;
        P2 startDirection;
        I stop = never; // distance at which another path stopped it
        size_t stopNode = npos;
        int stopDirection = 0; // its direction at stopNode, in the node's chart
        int natural = 0; // 0 none yet, 1 a vertex, 2 a flagged mesh edge
        I naturalNumerator = 0, naturalDenominator = 1; // distance of that end
        size_t naturalCorner = 0; // 1: the corner of the vertex reached; 2: the half-edge reached
        P2 naturalDirection;
        I hitNumerator = 0, hitDenominator = 1; // 2: where along the half-edge
        struct Junction {
            I distance;
            size_t node;
            int forward; // the path's direction there, in the node's chart
        };
        std::vector<Junction> junctions;
    };

    struct Segment {
        size_t trace;
        P2 start, direction; // the path in this face: start + t * direction, t its distance
        size_t face = 0;
        double from = 0.0, to = 0.0; // distances where it enters and leaves the face
    };

    struct Event {
        I key;
        int type; // 0: a path enters a face, 1: two paths meet
        size_t index, order;
        bool operator<(const Event& other) const
        {
            return std::tie(key, type, order) > std::tie(other.key, other.type, other.order);
        }
    };

    struct Entry {
        size_t trace, face;
        P2 start, direction;
        size_t inEdge; // half-edge of the face it comes in through
        double from; // distance there
    };

    struct Meeting {
        size_t first, second;
        I firstDistance, secondDistance;
        size_t face;
        P2 point, firstDirection, secondDirection;
        bool headOn;
    };

    struct NodeEntry {
        int key, ordinal;
        size_t arc;
        int end;
    };

    struct Node {
        int kind = 0; // 0 a mesh vertex, 1 a point inside a face or on an edge, 2 a point on a flagged edge
        bool critical = false;
        bool cyclic = true;
        int quarters = 4;
        std::vector<NodeEntry> entries;
    };

    struct Arc {
        size_t node[2] = { npos, npos };
        int entry[2] = { -1, -1 };
        double length = 0.0;
        bool oneSided = false; // a border edge: only node[0] -> node[1] has a cell on its left
        bool critical = false; // a held or border edge on a map line
    };

    class Builder {
    public:
        Builder(const SurfaceMesh& mesh, std::vector<I>& uv, const std::vector<signed char>& held, double unit, TMeshReport& report)
            : m_mesh(mesh)
            , m_uv(uv)
            , m_held(held)
            , m_unit(unit)
            , m_report(report)
        {
        }

        void run()
        {
            const size_t corners = m_mesh.cornerCount();
            if (!computeTransitions()) {
                m_report.reason = TMeshReport::NotSeamless;
                return;
            }
            m_report.badFaces = countBadFaces();
            if (m_report.badFaces > 0) {
                m_report.reason = TMeshReport::BadFaces;
                return;
            }
            m_flagged.assign(corners, 0);
            for (size_t c = 0; c < corners; ++c) {
                const size_t oc = m_mesh.oppositeCorner(c);
                m_flagged[c] = oc == npos || (c < m_held.size() && m_held[c] != 0) || (oc < m_held.size() && m_held[oc] != 0);
            }
            computeAligned();
            for (size_t c = 0; c < corners; ++c) {
                const size_t oc = m_mesh.oppositeCorner(c);
                if (!m_flagged[c] || (oc != npos && oc < c))
                    continue;
                ++m_report.flaggedEdges;
                if (oc == npos) {
                    ++m_report.borderEdges;
                    m_report.borderUnaligned += !m_aligned[c];
                } else
                    m_report.heldUnaligned += !m_aligned[c];
            }
            if (!classifyAndShift())
                return;
            if (!computeTransitions()) {
                m_report.reason = TMeshReport::NotSeamless;
                return;
            }
            if (countBadFaces() > 0) {
                m_report.reason = TMeshReport::BadAfterShift;
                return;
            }
            computeAligned();
            if (!startTraces() || !simulate())
                return;
            assemble();
        }

    private:
        P2 at(size_t corner) const { return { m_uv[2 * corner], m_uv[2 * corner + 1] }; }
        size_t next(size_t c) const { return m_mesh.nextCorner(c); }
        size_t previous(size_t c) const { return m_mesh.previousCorner(c); }
        void anomaly() { ++m_report.anomalies; }

        // Per half-edge c with a neighbour: the point x of the neighbour's
        // chart is rot(x, m_turn[c]) + m_shift[c] in this face's chart.
        bool computeTransitions()
        {
            const size_t corners = m_mesh.cornerCount();
            m_turn.assign(corners, 0);
            m_shift.assign(corners, P2());
            for (size_t c = 0; c < corners; ++c) {
                const size_t oc = m_mesh.oppositeCorner(c);
                if (oc == npos)
                    continue;
                const P2 here = at(next(c)) - at(c);
                const P2 there = at(oc) - at(next(oc));
                int turn = -1;
                for (int r = 0; r < 4 && turn < 0; ++r)
                    if (rot(there, r) == here)
                        turn = r;
                if (turn < 0)
                    return false;
                m_turn[c] = turn;
                m_shift[c] = at(c) - rot(at(next(oc)), turn);
            }
            return true;
        }

        size_t countBadFaces() const
        {
            size_t bad = 0;
            for (size_t f = 0; f < m_mesh.faceCount(); ++f)
                bad += cross(at(3 * f + 1) - at(3 * f), at(3 * f + 2) - at(3 * f)) <= 0;
            return bad;
        }

        void computeAligned()
        {
            m_aligned.assign(m_mesh.cornerCount(), 0);
            for (size_t c = 0; c < m_aligned.size(); ++c) {
                const P2 e = at(next(c)) - at(c);
                m_aligned[c] = (e.x == 0) != (e.y == 0);
            }
        }

        bool fanOf(size_t vertex, Fan* fan) const
        {
            const std::vector<size_t>& around = m_mesh.cornersAroundVertex(vertex);
            fan->corners.clear();
            fan->turns.clear();
            fan->closed = true;
            if (around.empty())
                return true;
            size_t start = around[0];
            for (size_t c : around)
                if (m_mesh.oppositeCorner(c) == npos) {
                    start = c;
                    fan->closed = false;
                    break;
                }
            size_t c = start;
            int turns = 0;
            while (fan->corners.size() <= around.size()) {
                fan->corners.push_back(c);
                fan->turns.push_back(turns);
                const size_t o = m_mesh.oppositeCorner(previous(c));
                if (o == npos) {
                    if (fan->closed)
                        return false;
                    break;
                }
                if (o == start)
                    break;
                turns -= m_turn[o];
                c = o;
            }
            return fan->corners.size() == around.size();
        }

        // The map directions around a vertex in counter-clockwise order,
        // with the flagged edges that are on none of them in their place.
        void slotsOf(const Fan& fan, std::vector<Slot>* slots, int* quarters) const
        {
            slots->clear();
            int n = 0;
            for (size_t c : fan.corners) {
                const P2 a = at(c), first = at(next(c)) - a, second = at(previous(c)) - a;
                int along = -1;
                for (int k = 0; k < 4; ++k)
                    if (cross(first, axisDirection[k]) == 0 && dot(first, axisDirection[k]) > 0)
                        along = k;
                if (along >= 0)
                    slots->push_back({ c, along, n++, false });
                else if (m_flagged[c])
                    slots->push_back({ c, 4, -1, false });
                int inside[4], count = 0;
                for (int k = 0; k < 4; ++k)
                    if (cross(first, axisDirection[k]) > 0 && cross(axisDirection[k], second) > 0)
                        inside[count++] = k;
                std::sort(inside, inside + count, [](int p, int q) { return cross(axisDirection[p], axisDirection[q]) > 0; });
                for (int i = 0; i < count; ++i)
                    slots->push_back({ c, inside[i], n++, true });
            }
            if (!fan.closed && !fan.corners.empty()) {
                const size_t c = fan.corners.back();
                const P2 second = at(previous(c)) - at(c);
                bool along = false;
                for (int k = 0; k < 4; ++k)
                    along = along || (cross(second, axisDirection[k]) == 0 && dot(second, axisDirection[k]) > 0);
                slots->push_back({ c, 5, along ? n++ : -1, false });
            }
            *quarters = n;
        }

        // Which vertices are start points, which lie inside a held line, and
        // the one-unit move of the others onto odd coordinates.
        bool classifyAndShift()
        {
            const size_t vertices = m_mesh.vertexCount();
            m_class.assign(vertices, Free);
            std::vector<int> lineAxis(vertices, 0);
            std::vector<std::array<size_t, 2>> lineNeighbours(vertices, { npos, npos });
            std::vector<Fan> fans(vertices);
            // Per vertex its held edges on map lines: the direction out of
            // the vertex (in the chart of its first corner) and the vertex
            // at the other end.
            std::vector<std::vector<std::pair<int, size_t>>> heldLines(vertices);
            std::vector<char> isCone(vertices, 0);
            std::vector<size_t> lineEnds;
            m_onlyDirection.assign(vertices, -1);
            std::vector<Slot> slots;
            for (size_t p = 0; p < vertices; ++p) {
                if (!fanOf(p, &fans[p])) {
                    m_report.reason = TMeshReport::NonManifold;
                    return false;
                }
                const Fan& f = fans[p];
                if (f.corners.empty())
                    continue;
                int quarters = 0;
                slotsOf(f, &slots, &quarters);
                const bool cone = f.closed && quarters != 4;
                m_report.cones += cone;
                std::vector<int> alignedDirections;
                std::vector<size_t> alignedNeighbours;
                size_t unaligned = 0;
                for (size_t i = 0; i < f.corners.size(); ++i) {
                    const size_t c = f.corners[i];
                    if (!m_flagged[c])
                        continue;
                    if (!m_aligned[c]) {
                        ++unaligned;
                        continue;
                    }
                    const P2 e = at(next(c)) - at(c);
                    alignedDirections.push_back(directionIndex(rot({ (I)sign(e.x), (I)sign(e.y) }, f.turns[i])));
                    alignedNeighbours.push_back(m_mesh.cornerVertex(next(c)));
                }
                if (!f.closed) {
                    const size_t c = f.corners.back(), in = previous(c);
                    if (!m_aligned[in])
                        ++unaligned;
                    else {
                        const P2 e = at(in) - at(c);
                        alignedDirections.push_back(directionIndex(rot({ (I)sign(e.x), (I)sign(e.y) }, f.turns.back())));
                        alignedNeighbours.push_back(m_mesh.cornerVertex(in));
                    }
                }
                isCone[p] = cone;
                for (size_t i = 0; i < alignedDirections.size(); ++i)
                    heldLines[p].push_back({ alignedDirections[i], alignedNeighbours[i] });
                if (!cone && f.closed && alignedDirections.size() == 1 && unaligned == 0)
                    lineEnds.push_back(p);
                if (cone)
                    m_class[p] = NodeVertex;
                else if (alignedDirections.empty())
                    m_class[p] = Free;
                else if (alignedDirections.size() == 2 && unaligned == 0 && (alignedDirections[0] + 2) % 4 == alignedDirections[1]) {
                    m_class[p] = LineInterior;
                    lineAxis[p] = alignedDirections[0] % 2;
                    lineNeighbours[p] = { alignedNeighbours[0], alignedNeighbours[1] };
                } else
                    m_class[p] = NodeVertex;
            }
            // The end of a held line that has a cone on it sends out only the
            // line's straight continuation: the path from the cone runs along
            // the line and on past its end (Campen et al. 2015, 9.1; plan
            // addendum 2). A line with no cone keeps its ends as full start
            // points.
            for (size_t end : lineEnds) {
                size_t from = end, here = heldLines[end][0].second;
                bool cone = false;
                for (size_t steps = 0; steps <= vertices && here != npos; ++steps) {
                    if (isCone[here]) {
                        cone = true;
                        break;
                    }
                    int back = -1;
                    for (const auto& line : heldLines[here])
                        if (line.second == from)
                            back = line.first;
                    size_t onward = npos;
                    for (const auto& line : heldLines[here])
                        if (back >= 0 && line.first == (back + 2) % 4)
                            onward = line.second;
                    from = here;
                    here = onward;
                }
                if (cone) {
                    m_onlyDirection[end] = (heldLines[end][0].first + 2) % 4;
                    ++m_report.conedLineEnds;
                }
            }
            // A closed held loop with no start point on it gets one, at its
            // vertex with the lowest index (plan addendum 1).
            std::vector<char> seen(vertices, 0);
            for (size_t p = 0; p < vertices; ++p) {
                if (m_class[p] != LineInterior || seen[p])
                    continue;
                std::vector<size_t> loop { p };
                seen[p] = 1;
                bool open = false;
                for (size_t i = 0; i < loop.size(); ++i)
                    for (size_t q : lineNeighbours[loop[i]]) {
                        if (q == npos || m_class[q] != LineInterior)
                            open = true;
                        else if (!seen[q]) {
                            seen[q] = 1;
                            loop.push_back(q);
                        }
                    }
                if (!open) {
                    m_class[*std::min_element(loop.begin(), loop.end())] = NodeVertex;
                    ++m_report.seeds;
                }
            }
            // A connected piece with no start point at all gets one.
            std::vector<size_t> piece(m_mesh.faceCount(), npos);
            size_t pieces = 0;
            for (size_t f0 = 0; f0 < m_mesh.faceCount(); ++f0) {
                if (piece[f0] != npos)
                    continue;
                std::vector<size_t> stack { f0 };
                piece[f0] = pieces;
                bool hasNode = false;
                size_t seed = npos, fallback = npos;
                while (!stack.empty()) {
                    const size_t f = stack.back();
                    stack.pop_back();
                    for (size_t c = 3 * f; c < 3 * f + 3; ++c) {
                        const size_t v = m_mesh.cornerVertex(c);
                        hasNode = hasNode || m_class[v] == NodeVertex;
                        fallback = std::min(fallback, v);
                        if (m_class[v] == Free && fans[v].closed)
                            seed = std::min(seed, v);
                        const size_t oc = m_mesh.oppositeCorner(c);
                        if (oc != npos && piece[oc / 3] == npos) {
                            piece[oc / 3] = pieces;
                            stack.push_back(oc / 3);
                        }
                    }
                }
                if (!hasNode) {
                    m_class[seed != npos ? seed : fallback] = NodeVertex;
                    ++m_report.seeds;
                }
                ++pieces;
            }
            for (size_t p = 0; p < vertices; ++p) {
                if (m_class[p] == NodeVertex || fans[p].corners.empty())
                    continue;
                const P2 move = m_class[p] == Free ? P2 { 1, 1 } : (lineAxis[p] == 0 ? P2 { 1, 0 } : P2 { 0, 1 });
                for (size_t i = 0; i < fans[p].corners.size(); ++i) {
                    const P2 here = rot(move, -fans[p].turns[i]);
                    m_uv[2 * fans[p].corners[i]] += here.x;
                    m_uv[2 * fans[p].corners[i] + 1] += here.y;
                }
            }
            return true;
        }

        const std::vector<Slot>& slotsAt(size_t vertex)
        {
            auto found = m_slots.find(vertex);
            if (found != m_slots.end())
                return found->second.first;
            Fan fan;
            fanOf(vertex, &fan);
            std::pair<std::vector<Slot>, std::pair<int, bool>>& stored = m_slots[vertex];
            slotsOf(fan, &stored.first, &stored.second.first);
            stored.second.second = fan.closed;
            return stored.first;
        }

        bool startTraces()
        {
            // An unflagged edge that lies exactly on a map line out of a
            // start point joins two start points: it is taken as an edge of
            // the T-mesh from the outset.
            for (size_t p = 0; p < m_mesh.vertexCount(); ++p) {
                if (m_class[p] != NodeVertex || m_mesh.cornersAroundVertex(p).empty())
                    continue;
                Fan fan;
                fanOf(p, &fan);
                std::vector<Slot> slots;
                int quarters = 0;
                slotsOf(fan, &slots, &quarters);
                for (const Slot& slot : slots)
                    if (slot.slot < 4 && !slot.inside && !m_flagged[slot.corner]) {
                        if (m_class[m_mesh.cornerVertex(next(slot.corner))] != NodeVertex)
                            anomaly();
                        m_flagged[slot.corner] = 1;
                        m_flagged[m_mesh.oppositeCorner(slot.corner)] = 1;
                        ++m_report.alignedNodeEdges;
                    }
            }
            m_segmentsInFace.assign(m_mesh.faceCount(), {});
            for (size_t p = 0; p < m_mesh.vertexCount(); ++p) {
                if (m_class[p] != NodeVertex || m_mesh.cornersAroundVertex(p).empty())
                    continue;
                bool fires = false;
                Fan fan;
                fanOf(p, &fan);
                for (const Slot& slot : slotsAt(p)) {
                    if (!slot.inside)
                        continue;
                    if (m_onlyDirection[p] >= 0) {
                        const size_t i = std::find(fan.corners.begin(), fan.corners.end(), slot.corner) - fan.corners.begin();
                        if (directionIndex(rot(axisDirection[slot.slot], fan.turns[i])) != m_onlyDirection[p])
                            continue;
                    }
                    Trace trace;
                    trace.vertex = p;
                    trace.startCorner = slot.corner;
                    trace.startDirection = axisDirection[slot.slot];
                    m_traces.push_back(trace);
                    fires = true;
                }
                m_report.startPoints += fires;
            }
            m_report.traces = m_traces.size();
            return true;
        }

        void push(I key, int type, size_t index)
        {
            m_queue.push({ key, type, index, m_order++ });
        }

        // The path's piece in one face: where it leaves, and the meetings
        // with the pieces already there.
        void enterFace(size_t traceIndex, size_t face, P2 start, P2 direction, size_t inEdge, size_t startCorner, double from)
        {
            Trace& trace = m_traces[traceIndex];
            const auto side = [&](size_t corner) { return cross(direction, at(corner) - start); };
            size_t out = npos;
            if (startCorner != npos) {
                out = next(startCorner);
                if (sign(side(out)) * sign(side(next(out))) >= 0) {
                    anomaly();
                    return;
                }
            } else {
                const size_t third = previous(inEdge);
                const int s = sign(side(third));
                if (s == 0) {
                    trace.natural = 1;
                    trace.naturalNumerator = dot(at(third) - start, direction);
                    trace.naturalDenominator = 1;
                    trace.naturalCorner = third;
                    trace.naturalDirection = direction;
                } else
                    out = s == sign(side(inEdge)) ? next(inEdge) : third;
            }
            const size_t segmentIndex = m_segments.size();
            m_segments.push_back({ traceIndex, start, direction, face, from, from });
            if (trace.natural == 1 && trace.naturalCorner == (startCorner == npos ? previous(inEdge) : npos))
                m_segments.back().to = (double)trace.naturalNumerator;
            ++m_report.segments;
            const P2 a = at(3 * face), b = at(3 * face + 1), c = at(3 * face + 2);
            for (size_t otherIndex : m_segmentsInFace[face]) {
                const Segment& other = m_segments[otherIndex];
                Meeting meeting;
                meeting.first = traceIndex;
                meeting.second = other.trace;
                meeting.face = face;
                meeting.firstDirection = direction;
                meeting.secondDirection = other.direction;
                const I along = dot(direction, other.direction);
                if (along == 0) {
                    meeting.firstDistance = dot(other.start - start, direction);
                    meeting.secondDistance = dot(start - other.start, other.direction);
                    meeting.point = start + P2 { direction.x * meeting.firstDistance, direction.y * meeting.firstDistance };
                    meeting.headOn = false;
                } else {
                    if (cross(direction, other.start - start) != 0)
                        continue;
                    if (along > 0) {
                        anomaly();
                        continue;
                    }
                    const I gap = dot(start - other.start, other.direction);
                    if (gap <= 0 || gap % 2 != 0)
                        continue;
                    meeting.firstDistance = meeting.secondDistance = gap / 2;
                    meeting.point = start + P2 { direction.x * (gap / 2), direction.y * (gap / 2) };
                    meeting.headOn = true;
                }
                if (meeting.firstDistance <= 0 || meeting.secondDistance <= 0)
                    continue;
                const P2 x = meeting.point;
                if (x == a || x == b || x == c)
                    continue;
                if (cross(b - a, x - a) < 0 || cross(c - b, x - b) < 0 || cross(a - c, x - c) < 0)
                    continue;
                m_meetings.push_back(meeting);
                push(std::max(meeting.firstDistance, meeting.secondDistance), 1, m_meetings.size() - 1);
            }
            m_segmentsInFace[face].push_back(segmentIndex);
            if (out == npos)
                return;
            const I sa = side(out), sb = side(next(out));
            I denominator = sa - sb;
            I numerator = dot(at(out) - start, direction) * denominator + dot(at(next(out)) - at(out), direction) * sa;
            I hit = sa;
            if (denominator < 0) {
                denominator = -denominator;
                numerator = -numerator;
                hit = -hit;
            }
            m_segments[segmentIndex].to = (double)numerator / (double)denominator;
            if (m_flagged[out]) {
                trace.natural = 2;
                trace.naturalNumerator = numerator;
                trace.naturalDenominator = denominator;
                trace.naturalCorner = out;
                trace.naturalDirection = direction;
                trace.hitNumerator = hit;
                trace.hitDenominator = denominator;
                return;
            }
            const size_t oc = m_mesh.oppositeCorner(out);
            m_entries.push_back({ traceIndex, oc / 3, rot(start - m_shift[out], -m_turn[out]), rot(direction, -m_turn[out]), oc,
                (double)numerator / (double)denominator });
            push(floorDivide(numerator, denominator), 0, m_entries.size() - 1);
        }

        // The node at a whole-number point of a face, and the turn that
        // takes a direction of this face's chart into the node's chart.
        std::pair<size_t, int> pointNode(size_t face, P2 x)
        {
            size_t home = face;
            int turn = 0;
            for (size_t e = 3 * face; e < 3 * face + 3; ++e) {
                if (cross(at(next(e)) - at(e), x - at(e)) != 0)
                    continue;
                const size_t oc = m_mesh.oppositeCorner(e);
                if (m_flagged[e] || oc == npos) {
                    anomaly();
                    break;
                }
                if (oc / 3 < face) {
                    home = oc / 3;
                    turn = -m_turn[e];
                    x = rot(x - m_shift[e], -m_turn[e]);
                }
                break;
            }
            const auto key = std::make_tuple(home, x.x, x.y);
            auto found = m_pointNodes.find(key);
            if (found == m_pointNodes.end()) {
                found = m_pointNodes.emplace(key, m_nodes.size()).first;
                Node node;
                node.kind = 1;
                m_nodes.push_back(node);
            }
            return { found->second, turn };
        }

        bool simulate()
        {
            for (size_t i = 0; i < m_traces.size(); ++i) {
                const Trace& trace = m_traces[i];
                m_entries.push_back({ i, trace.startCorner / 3, at(trace.startCorner), trace.startDirection, npos, 0.0 });
                push(0, 0, m_entries.size() - 1);
            }
            const size_t budget = 64 * m_mesh.faceCount() + 100000;
            while (!m_queue.empty()) {
                const Event event = m_queue.top();
                m_queue.pop();
                if (event.type == 0) {
                    const Entry entry = m_entries[event.index];
                    Trace& trace = m_traces[entry.trace];
                    if (trace.stop <= event.key && entry.inEdge != npos)
                        continue;
                    if (m_segments.size() > budget) {
                        m_report.reason = TMeshReport::Budget;
                        return false;
                    }
                    enterFace(entry.trace, entry.face, entry.start, entry.direction, entry.inEdge,
                        entry.inEdge == npos ? trace.startCorner : npos, entry.from);
                    continue;
                }
                const Meeting& meeting = m_meetings[event.index];
                Trace& first = m_traces[meeting.first];
                Trace& second = m_traces[meeting.second];
                if (first.stop < meeting.firstDistance || second.stop < meeting.secondDistance)
                    continue;
                const std::pair<size_t, int> node = pointNode(meeting.face, meeting.point);
                const int firstDirection = directionIndex(rot(meeting.firstDirection, node.second));
                const int secondDirection = directionIndex(rot(meeting.secondDirection, node.second));
                const auto stop = [&](Trace& trace, I distance, int direction) {
                    if (trace.stop > distance) {
                        trace.stop = distance;
                        trace.stopNode = node.first;
                        trace.stopDirection = direction;
                    }
                };
                if (meeting.headOn) {
                    m_report.headOn += first.stop > meeting.firstDistance;
                    stop(first, meeting.firstDistance, firstDirection);
                    stop(second, meeting.secondDistance, secondDirection);
                    continue;
                }
                bool firstLoses = meeting.firstDistance > meeting.secondDistance;
                if (meeting.firstDistance == meeting.secondDistance) {
                    // Arrival at the same moment: give way to the right.
                    firstLoses = cross(meeting.firstDirection, meeting.secondDirection) > 0;
                    ++m_report.ties;
                }
                if (firstLoses) {
                    stop(first, meeting.firstDistance, firstDirection);
                    second.junctions.push_back({ meeting.secondDistance, node.first, secondDirection });
                } else {
                    stop(second, meeting.secondDistance, secondDirection);
                    first.junctions.push_back({ meeting.firstDistance, node.first, firstDirection });
                }
            }
            for (const Trace& trace : m_traces)
                if (trace.natural == 0 && trace.stop == never) {
                    m_report.reason = TMeshReport::Budget;
                    return false;
                }
            return true;
        }

        static bool criticalEnds()
        {
            const char* value = std::getenv("AUTOREMESHER_CRITICAL_ENDS");
            return nullptr != value && std::string(value) == "1";
        }

        size_t vertexNode(size_t vertex)
        {
            auto found = m_vertexNodes.find(vertex);
            if (found != m_vertexNodes.end())
                return found->second;
            Node node;
            node.kind = 0;
            // Research (track critical-ends, --experiment critical_ends=1): the
            // end of a held line that sends out one path only is critical too,
            // so the numbers put it on a whole point. Unset: not critical
            // (Campen et al. 2015, 9.1; plan addendum 2).
            node.critical = m_class[vertex] == NodeVertex && (m_onlyDirection[vertex] < 0 || criticalEnds());
            slotsAt(vertex);
            node.quarters = m_slots[vertex].second.first;
            node.cyclic = m_slots[vertex].second.second;
            m_nodes.push_back(node);
            m_vertexNodes[vertex] = m_nodes.size() - 1;
            return m_nodes.size() - 1;
        }

        void attachAtVertex(size_t vertex, size_t corner, int slot, size_t arc, int end)
        {
            const size_t node = vertexNode(vertex);
            const std::vector<Slot>& slots = slotsAt(vertex);
            for (size_t i = 0; i < slots.size(); ++i)
                if (slots[i].corner == corner && slots[i].slot == slot) {
                    m_nodes[node].entries.push_back({ (int)i, slots[i].ordinal, arc, end });
                    m_arcs[arc].node[end] = node;
                    return;
                }
            anomaly();
            m_nodes[node].entries.push_back({ (int)slots.size(), -1, arc, end });
            m_arcs[arc].node[end] = node;
        }

        void attach(size_t node, int key, int ordinal, size_t arc, int end)
        {
            m_nodes[node].entries.push_back({ key, ordinal, arc, end });
            m_arcs[arc].node[end] = node;
        }

        // The node where a path ran into a flagged mesh edge, and the side
        // of the edge's own half-edge it came from (0 its face, 1 the other).
        std::pair<size_t, int> edgeNode(size_t halfEdge, I numerator, I denominator)
        {
            const size_t oc = m_mesh.oppositeCorner(halfEdge);
            const size_t own = oc == npos ? halfEdge : std::min(halfEdge, oc);
            if (own != halfEdge)
                numerator = denominator - numerator;
            std::vector<EdgeHit>& hits = m_edgeHits[own];
            for (const EdgeHit& hit : hits)
                if (hit.numerator * denominator == numerator * hit.denominator)
                    return { hit.node, own == halfEdge ? 0 : 1 };
            Node node;
            node.kind = 2;
            node.cyclic = oc != npos;
            m_nodes.push_back(node);
            hits.push_back({ numerator, denominator, m_nodes.size() - 1 });
            return { m_nodes.size() - 1, own == halfEdge ? 0 : 1 };
        }

        int alongSlot(size_t halfEdge) const
        {
            const P2 e = at(next(halfEdge)) - at(halfEdge);
            if (!m_aligned[halfEdge])
                return 4;
            return directionIndex({ (I)sign(e.x), (I)sign(e.y) });
        }

        void assemble()
        {
            // Arcs along the paths.
            m_report.traceArcs.assign(m_traces.size(), {});
            for (size_t i = 0; i < m_traces.size(); ++i) {
                Trace& trace = m_traces[i];
                const bool stopped = trace.stop != never
                    && (trace.natural == 0 || trace.stop * trace.naturalDenominator < trace.naturalNumerator);
                const double end = stopped ? (double)trace.stop : (double)trace.naturalNumerator / (double)trace.naturalDenominator;
                m_traceEnd.push_back(end);
                m_report.longestTrace = std::max(m_report.longestTrace, end * m_unit);
                m_report.totalTraceLength += end * m_unit;
                std::sort(trace.junctions.begin(), trace.junctions.end(),
                    [](const Trace::Junction& a, const Trace::Junction& b) { return a.distance < b.distance; });
                size_t lastNode = npos;
                int lastForward = 0;
                double lastDistance = 0.0;
                const auto arcTo = [&](size_t node, double distance) {
                    m_arcs.push_back(Arc());
                    const size_t arc = m_arcs.size() - 1;
                    m_arcs[arc].length = (distance - lastDistance) * m_unit;
                    if (lastNode == npos)
                        attachAtVertex(trace.vertex, trace.startCorner, directionIndex(trace.startDirection), arc, 0);
                    else
                        attach(lastNode, lastForward, lastForward, arc, 0);
                    m_report.traceArcs[i].push_back(arc);
                    (void)node;
                    return arc;
                };
                for (const Trace::Junction& junction : trace.junctions) {
                    if ((double)junction.distance >= end || junction.node == lastNode)
                        continue;
                    const size_t arc = arcTo(junction.node, (double)junction.distance);
                    m_arcEnd[arc] = { junction.distance, 1 };
                    attach(junction.node, (junction.forward + 2) % 4, (junction.forward + 2) % 4, arc, 1);
                    lastNode = junction.node;
                    lastForward = junction.forward;
                    lastDistance = (double)junction.distance;
                }
                const size_t arc = arcTo(npos, end);
                m_arcEnd[arc] = stopped ? std::make_pair(trace.stop, (I)1) : std::make_pair(trace.naturalNumerator, trace.naturalDenominator);
                if (stopped) {
                    const int back = (trace.stopDirection + 2) % 4;
                    attach(trace.stopNode, back, back, arc, 1);
                } else if (trace.natural == 1) {
                    attachAtVertex(m_mesh.cornerVertex(trace.naturalCorner), trace.naturalCorner,
                        directionIndex(rot(trace.naturalDirection, 2)), arc, 1);
                } else {
                    const std::pair<size_t, int> node = edgeNode(trace.naturalCorner, trace.hitNumerator, trace.hitDenominator);
                    const size_t oc = m_mesh.oppositeCorner(trace.naturalCorner);
                    const size_t own = oc == npos ? trace.naturalCorner : std::min(trace.naturalCorner, oc);
                    const int key = node.second == 0 ? 1 : 3;
                    attach(node.first, key, m_aligned[own] ? key : -1, arc, 1);
                }
            }
            // Arcs along the flagged mesh edges, cut where paths ran into them.
            size_t flaggedOnArcs = 0;
            for (size_t c = 0; c < m_mesh.cornerCount(); ++c) {
                const size_t oc = m_mesh.oppositeCorner(c);
                if (!m_flagged[c] || (oc != npos && oc < c))
                    continue;
                ++flaggedOnArcs;
                std::vector<EdgeHit> hits;
                auto found = m_edgeHits.find(c);
                if (found != m_edgeHits.end())
                    hits = found->second;
                std::sort(hits.begin(), hits.end(), [](const EdgeHit& a, const EdgeHit& b) {
                    return a.numerator * b.denominator < b.numerator * a.denominator;
                });
                const P2 e = at(next(c)) - at(c);
                const double whole = std::sqrt((double)e.x * (double)e.x + (double)e.y * (double)e.y) * m_unit;
                const int ordinalKey = m_aligned[c] ? 1 : 0;
                size_t lastNode = npos;
                double last = 0.0;
                m_flaggedArcs.push_back({ c, m_arcs.size(), hits.size() + 1 });
                for (size_t i = 0; i <= hits.size(); ++i) {
                    const double here = i < hits.size() ? (double)hits[i].numerator / (double)hits[i].denominator : 1.0;
                    m_arcs.push_back(Arc());
                    const size_t arc = m_arcs.size() - 1;
                    m_arcs[arc].length = (here - last) * whole;
                    m_arcs[arc].oneSided = oc == npos;
                    m_arcs[arc].critical = m_aligned[c] != 0;
                    if (lastNode == npos)
                        attachAtVertex(m_mesh.cornerVertex(c), c, alongSlot(c), arc, 0);
                    else
                        attach(lastNode, 0, ordinalKey ? 0 : -1, arc, 0);
                    if (i < hits.size())
                        attach(hits[i].node, 2, ordinalKey ? 2 : -1, arc, 1);
                    else if (oc != npos)
                        attachAtVertex(m_mesh.cornerVertex(next(c)), oc, alongSlot(oc), arc, 1);
                    else
                        attachAtVertex(m_mesh.cornerVertex(next(c)), next(c), 5, arc, 1);
                    lastNode = i < hits.size() ? hits[i].node : npos;
                    last = here;
                }
            }
            m_report.flaggedEdges = 0;
            for (size_t c = 0; c < m_mesh.cornerCount(); ++c) {
                const size_t oc = m_mesh.oppositeCorner(c);
                m_report.flaggedEdges += m_flagged[c] && (oc == npos || c < oc);
            }
            m_report.flaggedEdgesOffArcs = m_report.flaggedEdges - flaggedOnArcs;
            // The order of the arcs around each node.
            for (size_t n = 0; n < m_nodes.size(); ++n) {
                Node& node = m_nodes[n];
                std::stable_sort(node.entries.begin(), node.entries.end(),
                    [](const NodeEntry& a, const NodeEntry& b) { return a.key < b.key; });
                for (size_t i = 0; i < node.entries.size(); ++i) {
                    if (i > 0 && node.entries[i].key == node.entries[i - 1].key)
                        anomaly();
                    m_arcs[node.entries[i].arc].entry[node.entries[i].end] = (int)i;
                }
                if (node.entries.size() != 2)
                    ++m_report.nodes;
                if (node.kind != 0)
                    ++m_report.tJunctions;
            }
            m_report.arcs = m_arcs.size();
            m_report.arcLength.resize(m_arcs.size());
            for (size_t a = 0; a < m_arcs.size(); ++a)
                m_report.arcLength[a] = m_arcs[a].length;
            walkCells();
            TMeshGraph& graph = m_report.graph;
            graph.complete = m_report.cellsNonAxis == 0 && m_report.cellsNotFourCorners == 0 && m_report.anomalies == 0;
            for (const Node& node : m_nodes) {
                TMeshGraph::Node out;
                out.critical = node.critical;
                out.cyclic = node.cyclic;
                out.quarters = node.quarters;
                for (const NodeEntry& entry : node.entries)
                    out.entries.push_back({ entry.arc, entry.end, entry.ordinal });
                graph.nodes.push_back(out);
            }
            for (const Arc& arc : m_arcs)
                graph.arcs.push_back({ { arc.node[0], arc.node[1] }, arc.length, arc.critical });
            const size_t corners = m_mesh.cornerCount();
            size_t border = 0, usedVertices = 0;
            for (size_t c = 0; c < corners; ++c)
                border += m_mesh.oppositeCorner(c) == npos;
            for (size_t v = 0; v < m_mesh.vertexCount(); ++v)
                usedVertices += !m_mesh.cornersAroundVertex(v).empty();
            const long euler = (long)usedVertices - (long)((corners + border) / 2) + (long)m_mesh.faceCount();
            m_report.eulerDefect = (long)m_nodes.size() - (long)m_arcs.size() + (long)m_report.cells - euler;
            for (size_t f = 0; f < m_mesh.faceCount(); ++f)
                m_report.mapArea += .5 * (double)cross(at(3 * f + 1) - at(3 * f), at(3 * f + 2) - at(3 * f)) * m_unit * m_unit;
            if (m_report.anomalies > 0)
                m_report.reason = TMeshReport::Anomaly;
        }

    public:
        // The T-mesh as line pieces on the surface: the pieces of the paths
        // face by face, then the flagged mesh edges.
        // Everything a second implementation needs to rebuild the partition
        // (research, part D): the mesh, the exact map as traced, the paths
        // face by face, the nodes' places, the arcs and the cells. Tokens
        // separated by blanks, a keyword before each section.
        std::string geometry() const
        {
            std::ostringstream out;
            out.precision(17);
            out << "unit " << m_unit;
            out << " V " << m_mesh.vertexCount();
            for (size_t v = 0; v < m_mesh.vertexCount(); ++v) {
                const Vector3& p = m_mesh.position(v);
                out << ' ' << p.x() << ' ' << p.y() << ' ' << p.z();
            }
            out << " F " << m_mesh.faceCount();
            for (size_t c = 0; c < m_mesh.cornerCount(); ++c) {
                if (c % 3 == 0)
                    out << ' ' << m_mesh.cornerVertex(c) << ' ' << m_mesh.cornerVertex(c + 1) << ' ' << m_mesh.cornerVertex(c + 2);
                out << ' ' << m_uv[2 * c] << ' ' << m_uv[2 * c + 1];
            }
            out << " N " << m_nodes.size();
            std::vector<std::array<I, 3>> place(m_nodes.size(), std::array<I, 3>{ { -1, 0, 0 } });
            for (const auto& item : m_vertexNodes)
                place[item.second] = { { (I)item.first, 0, 0 } };
            for (const auto& item : m_pointNodes)
                place[item.second] = { { (I)std::get<0>(item.first), std::get<1>(item.first), std::get<2>(item.first) } };
            for (const auto& item : m_edgeHits)
                for (const EdgeHit& hit : item.second)
                    place[hit.node] = { { (I)item.first, hit.numerator, hit.denominator } };
            for (size_t n = 0; n < m_nodes.size(); ++n)
                out << ' ' << m_nodes[n].kind << ' ' << (m_nodes[n].critical ? 1 : 0) << ' ' << place[n][0] << ' ' << place[n][1] << ' ' << place[n][2];
            out << " A " << m_arcs.size();
            for (const Arc& arc : m_arcs)
                out << ' ' << arc.node[0] << ' ' << arc.node[1] << ' ' << (arc.critical ? 1 : 0) << ' ' << (arc.oneSided ? 1 : 0);
            out << " T " << m_traces.size();
            for (size_t i = 0; i < m_traces.size(); ++i) {
                const std::vector<size_t>& arcs = m_report.traceArcs[i];
                out << ' ' << m_traces[i].vertex << ' ' << arcs.size();
                for (size_t arc : arcs) {
                    const auto end = m_arcEnd.find(arc);
                    out << ' ' << arc << ' ' << end->second.first << ' ' << end->second.second;
                }
            }
            out << " S " << m_segments.size();
            for (const Segment& segment : m_segments)
                out << ' ' << segment.trace << ' ' << segment.face << ' ' << segment.start.x << ' ' << segment.start.y
                    << ' ' << segment.direction.x << ' ' << segment.direction.y;
            out << " G " << m_flaggedArcs.size();
            for (const auto& item : m_flaggedArcs)
                out << ' ' << item[0] << ' ' << item[1] << ' ' << item[2];
            out << " C " << m_report.graph.cells.size();
            for (const TMeshGraph::Cell& cell : m_report.graph.cells) {
                out << ' ' << cell.steps.size();
                for (const TMeshGraph::Cell::Step& step : cell.steps)
                    out << ' ' << step.arc << ' ' << step.direction << ' ' << (step.cornerAfter ? 1 : 0);
            }
            out << " end";
            return out.str();
        }

        void dump(const std::string& path) const
        {
            std::ofstream out(path);
            out.precision(9);
            size_t points = 0;
            const auto line = [&](const Vector3& a, const Vector3& b) {
                out << "v " << a.x() << " " << a.y() << " " << a.z() << "\nv " << b.x() << " " << b.y() << " " << b.z() << "\n";
                out << "l " << points + 1 << " " << points + 2 << "\n";
                points += 2;
            };
            for (const Segment& segment : m_segments) {
                if (segment.trace >= m_traceEnd.size())
                    continue;
                const double to = std::min(segment.to, m_traceEnd[segment.trace]);
                if (to <= segment.from)
                    continue;
                const size_t c = 3 * segment.face;
                const P2 a = at(c), b = at(c + 1), d = at(c + 2);
                const double area = (double)cross(b - a, d - a);
                const auto onSurface = [&](double t) {
                    const double x = (double)segment.start.x + t * (double)segment.direction.x - (double)a.x;
                    const double y = (double)segment.start.y + t * (double)segment.direction.y - (double)a.y;
                    const double wb = (x * (double)(d - a).y - y * (double)(d - a).x) / area;
                    const double wd = ((double)(b - a).x * y - (double)(b - a).y * x) / area;
                    return m_mesh.position(m_mesh.cornerVertex(c)) * (1.0 - wb - wd)
                        + m_mesh.position(m_mesh.cornerVertex(c + 1)) * wb + m_mesh.position(m_mesh.cornerVertex(c + 2)) * wd;
                };
                line(onSurface(segment.from), onSurface(to));
            }
            out << "o flagged_edges\n";
            for (size_t c = 0; c < m_mesh.cornerCount(); ++c) {
                const size_t oc = m_mesh.oppositeCorner(c);
                if (m_flagged[c] && (oc == npos || c < oc))
                    line(m_mesh.position(m_mesh.cornerVertex(c)), m_mesh.position(m_mesh.cornerVertex(next(c))));
            }
        }

    private:
        void walkCells()
        {
            std::vector<char> visited(2 * m_arcs.size(), 0);
            for (size_t a0 = 0; a0 < m_arcs.size(); ++a0)
                for (int d0 = 0; d0 < 2; ++d0) {
                    if (visited[2 * a0 + d0] || (m_arcs[a0].oneSided && d0 == 1))
                        continue;
                    size_t a = a0;
                    int d = d0;
                    int corners = 0;
                    bool nonAxis = false, reflex = false, broken = false;
                    TMeshGraph::Cell cell;
                    std::vector<double> sides;
                    double run = 0.0;
                    for (size_t steps = 0; steps <= 2 * m_arcs.size(); ++steps) {
                        visited[2 * a + d] = 1;
                        run += m_arcs[a].length;
                        const Node& node = m_nodes[m_arcs[a].node[1 - d]];
                        const int here = m_arcs[a].entry[1 - d];
                        int before = here - 1;
                        if (before < 0) {
                            if (!node.cyclic) {
                                broken = true;
                                break;
                            }
                            before = (int)node.entries.size() - 1;
                        }
                        const int from = node.entries[before].ordinal, to = node.entries[here].ordinal;
                        if (from < 0 || to < 0)
                            nonAxis = true;
                        else {
                            int quarters = to - from;
                            if (before >= here)
                                quarters += node.quarters;
                            if (quarters == 1) {
                                ++corners;
                                sides.push_back(run);
                                run = 0.0;
                            } else if (quarters != 2)
                                reflex = true;
                            cell.steps.push_back({ a, d, quarters == 1 });
                        }
                        a = node.entries[before].arc;
                        d = node.entries[before].end;
                        if (a == a0 && d == d0)
                            break;
                    }
                    if (broken) {
                        anomaly();
                        continue;
                    }
                    ++m_report.cells;
                    if (nonAxis) {
                        ++m_report.cellsNonAxis;
                        continue;
                    }
                    if (reflex || corners != 4) {
                        ++m_report.cellsNotFourCorners;
                        continue;
                    }
                    m_report.graph.cells.push_back(cell);
                    sides[0] += run;
                    m_report.cellArea += sides[0] * sides[1];
                    const double longest = *std::max_element(sides.begin(), sides.end());
                    const double mismatch = std::max(std::fabs(sides[0] - sides[2]), std::fabs(sides[1] - sides[3])) / std::max(longest, 1e-300);
                    m_report.worstSideMismatch = std::max(m_report.worstSideMismatch, mismatch);
                    m_report.cellsUnequalSides += mismatch > 1e-6;
                }
        }

        struct EdgeHit {
            I numerator, denominator;
            size_t node;
        };

        const SurfaceMesh& m_mesh;
        std::vector<I>& m_uv;
        const std::vector<signed char>& m_held;
        double m_unit;
        TMeshReport& m_report;
        std::vector<int> m_turn;
        std::vector<P2> m_shift;
        std::vector<char> m_flagged, m_aligned;
        std::vector<VertexClass> m_class;
        std::vector<int> m_onlyDirection; // per vertex: the one direction it sends a path in, -1 for all
        std::map<size_t, std::pair<std::vector<Slot>, std::pair<int, bool>>> m_slots;
        std::vector<Trace> m_traces;
        std::vector<double> m_traceEnd;
        std::vector<Segment> m_segments;
        std::vector<std::vector<size_t>> m_segmentsInFace;
        std::priority_queue<Event> m_queue;
        size_t m_order = 0;
        std::vector<Entry> m_entries;
        std::vector<Meeting> m_meetings;
        std::vector<Node> m_nodes;
        std::vector<Arc> m_arcs;
        std::map<std::tuple<size_t, I, I>, size_t> m_pointNodes;
        std::map<size_t, size_t> m_vertexNodes;
        std::map<size_t, std::vector<EdgeHit>> m_edgeHits;
        std::map<size_t, std::pair<I, I>> m_arcEnd; // per arc of a path: the distance of its far end, as a fraction
        std::vector<std::array<size_t, 3>> m_flaggedArcs; // half-edge, first arc, number of arcs
    };
}

TMeshReport traceTMesh(const SurfaceMesh& mesh, std::vector<std::int64_t> uv,
    const std::vector<signed char>& held, double unit, const std::string& dump, bool geometry)
{
    const auto start = std::chrono::steady_clock::now();
    TMeshReport report;
    if (uv.size() == 2 * mesh.cornerCount() && mesh.faceCount() > 0) {
        Builder builder(mesh, uv, held, unit, report);
        builder.run();
        if (!dump.empty() && (TMeshReport::Traced == report.reason || TMeshReport::Anomaly == report.reason))
            builder.dump(dump);
        if (geometry && TMeshReport::Traced == report.reason)
            report.geometry = builder.geometry();
    } else
        report.reason = TMeshReport::NotSeamless;
    report.seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
    return report;
}

}
