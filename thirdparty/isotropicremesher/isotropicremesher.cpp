/*
 *  Copyright (c) 2020-2021 Jeremy HU <jeremy-at-dust3d dot org>. All rights reserved. 
 *
 *  Permission is hereby granted, free of charge, to any person obtaining a copy
 *  of this software and associated documentation files (the "Software"), to deal
 *  in the Software without restriction, including without limitation the rights
 *  to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 *  copies of the Software, and to permit persons to whom the Software is
 *  furnished to do so, subject to the following conditions:

 *  The above copyright notice and this permission notice shall be included in all
 *  copies or substantial portions of the Software.

 *  THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 *  IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 *  FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 *  AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 *  LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 *  OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 *  SOFTWARE.
 */
#include <algorithm>
#include <cstdlib>
#include <string>
#include <algorithm>
#include <string>
#include <iostream>
#include <cmath>
#include "isotropicremesher.h"
#include "isotropichalfedgemesh.h"

IsotropicRemesher::~IsotropicRemesher()
{
    delete m_halfedgeMesh;
    delete m_featureSegmentTree;
    delete m_axisAlignedBoundingBoxTree;
    delete m_triangleBoxes;
    delete m_triangleNormals;
}

void IsotropicRemesher::setFeatureEdges(const std::vector<std::pair<size_t, size_t>> &edges,
    const std::vector<unsigned char> &flags)
{
    m_featureEdges = edges;
    m_featureEdgeFlags = flags;
}

void IsotropicRemesher::setTargetEdgeLength(double edgeLength)
{
    m_targetEdgeLength = edgeLength;
}

void IsotropicRemesher::setSmoothNormalDegrees(double degrees)
{
    m_smoothNormalDegrees = degrees;
}

Vector3 IsotropicRemesher::pnTriangleEdgeMidpoint(const Vector3 &p1, const Vector3 &p2,
    const Vector3 &n1, const Vector3 &n2)
{
    double d12 = Vector3::dotProduct(p2 - p1, n1);
    double d21 = Vector3::dotProduct(p1 - p2, n2);
    Vector3 p210 = (2.0 * p1 + p2 - d12 * n1) / 3.0;
    Vector3 p120 = (2.0 * p2 + p1 - d21 * n2) / 3.0;
    return (p1 + p2 + 3.0 * (p210 + p120)) / 8.0;
}

void IsotropicRemesher::setVertexTargetEdgeLengths(const std::vector<double> *targetLengths)
{
    m_vertexTargetEdgeLengths = targetLengths;
}

void IsotropicRemesher::setPinnedVertices(const std::vector<size_t> *pinnedVertices)
{
    m_pinnedVertices = pinnedVertices;
}

void IsotropicRemesher::setTargetTriangleCount(size_t triangleCount)
{
    m_targetTriangleCount = triangleCount;
}

void IsotropicRemesher::computeSmoothVertexNormals()
{
    m_smoothVertexNormals.assign(m_vertices->size(), Vector3());

    // Compute face normals and build adjacency
    std::vector<Vector3> faceNormals(m_triangles->size());
    std::vector<std::vector<size_t>> facesAroundVertex(m_vertices->size());
    for (size_t i = 0; i < m_triangles->size(); ++i) {
        const auto &tri = (*m_triangles)[i];
        faceNormals[i] = Vector3::normal((*m_vertices)[tri[0]],
            (*m_vertices)[tri[1]], (*m_vertices)[tri[2]]);
        for (size_t j = 0; j < 3; ++j)
            facesAroundVertex[tri[j]].push_back(i);
    }

    double thresholdRadians = m_smoothNormalDegrees * M_PI / 180.0;

    for (size_t vi = 0; vi < m_vertices->size(); ++vi) {
        const auto &incidentFaces = facesAroundVertex[vi];
        if (incidentFaces.empty())
            continue;

        // Compute angle-area weighted normal from all incident faces
        // within the angle threshold
        Vector3 weightedNormal;
        for (size_t fi : incidentFaces) {
            const auto &tri = (*m_triangles)[fi];
            double area = Vector3::area((*m_vertices)[tri[0]],
                (*m_vertices)[tri[1]], (*m_vertices)[tri[2]]);

            // Find the corner angle at this vertex for this triangle
            double cornerAngle = 0.0;
            if (tri[0] == vi)
                cornerAngle = Vector3::angle((*m_vertices)[tri[1]] - (*m_vertices)[tri[0]],
                    (*m_vertices)[tri[2]] - (*m_vertices)[tri[0]]);
            else if (tri[1] == vi)
                cornerAngle = Vector3::angle((*m_vertices)[tri[0]] - (*m_vertices)[tri[1]],
                    (*m_vertices)[tri[2]] - (*m_vertices)[tri[1]]);
            else
                cornerAngle = Vector3::angle((*m_vertices)[tri[0]] - (*m_vertices)[tri[2]],
                    (*m_vertices)[tri[1]] - (*m_vertices)[tri[2]]);

            weightedNormal += faceNormals[fi] * area * cornerAngle;
        }

        if (!weightedNormal.isZero())
            weightedNormal.normalize();

        // If threshold > 0, refine by excluding faces whose normals deviate
        // too far from the initial weighted average
        if (thresholdRadians > 0.0 && !weightedNormal.isZero()) {
            Vector3 refinedNormal;
            for (size_t fi : incidentFaces) {
                double angle = Vector3::angle(faceNormals[fi], weightedNormal);
                if (angle <= thresholdRadians) {
                    const auto &tri = (*m_triangles)[fi];
                    double area = Vector3::area((*m_vertices)[tri[0]],
                        (*m_vertices)[tri[1]], (*m_vertices)[tri[2]]);
                    double cornerAngle = 0.0;
                    if (tri[0] == vi)
                        cornerAngle = Vector3::angle((*m_vertices)[tri[1]] - (*m_vertices)[tri[0]],
                            (*m_vertices)[tri[2]] - (*m_vertices)[tri[0]]);
                    else if (tri[1] == vi)
                        cornerAngle = Vector3::angle((*m_vertices)[tri[0]] - (*m_vertices)[tri[1]],
                            (*m_vertices)[tri[2]] - (*m_vertices)[tri[1]]);
                    else
                        cornerAngle = Vector3::angle((*m_vertices)[tri[0]] - (*m_vertices)[tri[2]],
                            (*m_vertices)[tri[1]] - (*m_vertices)[tri[2]]);
                    refinedNormal += faceNormals[fi] * area * cornerAngle;
                }
            }
            if (!refinedNormal.isZero())
                m_smoothVertexNormals[vi] = refinedNormal.normalized();
        } else if (!weightedNormal.isZero()) {
            m_smoothVertexNormals[vi] = weightedNormal;
        }
    }
}

void IsotropicRemesher::subdivideMeshWithPNTriangles()
{
    m_smoothVertices.clear();
    m_smoothTriangles.clear();
    m_smoothTriangleNormals.clear();

    if (m_smoothVertexNormals.size() != m_vertices->size())
        return;

    // Reserve capacity: 3 edges + 1 center = 4 new verts per triangle, but
    // edge midpoints are shared between adjacent triangles. For simplicity
    // we create unique vertices per sub-triangle (higher vert count but
    // simpler indexing).
    m_smoothVertices.reserve(m_vertices->size() + m_triangles->size() * 3);
    m_smoothTriangles.reserve(m_triangles->size() * 4);
    m_smoothTriangleNormals.reserve(m_triangles->size() * 4);

    // Copy original vertices as the base set
    m_smoothVertices = *m_vertices;

    for (size_t i = 0; i < m_triangles->size(); ++i) {
        const auto &tri = (*m_triangles)[i];
        size_t i0 = tri[0], i1 = tri[1], i2 = tri[2];

        const Vector3 &p0 = (*m_vertices)[i0];
        const Vector3 &p1 = (*m_vertices)[i1];
        const Vector3 &p2 = (*m_vertices)[i2];
        const Vector3 &n0 = m_smoothVertexNormals[i0];
        const Vector3 &n1 = m_smoothVertexNormals[i1];
        const Vector3 &n2 = m_smoothVertexNormals[i2];

        // Compute PN Triangle edge midpoints
        Vector3 e01 = pnTriangleEdgeMidpoint(p0, p1, n0, n1);
        Vector3 e12 = pnTriangleEdgeMidpoint(p1, p2, n1, n2);
        Vector3 e20 = pnTriangleEdgeMidpoint(p2, p0, n2, n0);

        // Add new vertices
        size_t ie01 = m_smoothVertices.size(); m_smoothVertices.push_back(e01);
        size_t ie12 = m_smoothVertices.size(); m_smoothVertices.push_back(e12);
        size_t ie20 = m_smoothVertices.size(); m_smoothVertices.push_back(e20);

        // Four sub-triangles
        std::vector<std::vector<size_t>> subTris = {
            {i0, ie01, ie20},
            {i1, ie12, ie01},
            {i2, ie20, ie12},
            {ie01, ie12, ie20}
        };

        for (const auto &subTri : subTris) {
            m_smoothTriangles.push_back(subTri);
            m_smoothTriangleNormals.push_back(
                Vector3::normal(m_smoothVertices[subTri[0]],
                    m_smoothVertices[subTri[1]],
                    m_smoothVertices[subTri[2]])
            );
        }
    }
}

void IsotropicRemesher::buildAxisAlignedBoundingBoxTree()
{
    m_triangleBoxes = new std::vector<AxisAlignedBoudingBox>(m_triangles->size());
    
    for (size_t i = 0; i < (*m_triangleBoxes).size(); ++i) {
        addTriagleToAxisAlignedBoundingBox((*m_triangles)[i], &(*m_triangleBoxes)[i]);
        (*m_triangleBoxes)[i].updateCenter();
    }
    
    std::vector<size_t> faceIndices;
    for (size_t i = 0; i < (*m_triangleBoxes).size(); ++i)
        faceIndices.push_back(i);
    
    AxisAlignedBoudingBox groupBox;
    for (const auto &i: faceIndices) {
        addTriagleToAxisAlignedBoundingBox((*m_triangles)[i], &groupBox);
    }
    groupBox.updateCenter();
    
    delete m_axisAlignedBoundingBoxTree;
    m_axisAlignedBoundingBoxTree = new AxisAlignedBoudingBoxTree(m_triangleBoxes, 
        faceIndices, groupBox);
}

IsotropicRemesher::IsotropicRemesher(const std::vector<Vector3> *vertices,
        const std::vector<std::vector<size_t>> *triangles) :
    m_vertices(vertices),
    m_triangles(triangles)
{
    m_halfedgeMesh = new IsotropicHalfedgeMesh(*m_vertices, *m_triangles);
    m_initialAverageEdgeLength = m_halfedgeMesh->averageEdgeLength();
}

double IsotropicRemesher::initialAverageEdgeLength()
{
    return m_initialAverageEdgeLength;
}

void IsotropicRemesher::remesh(size_t iteration)
{
    const auto report = [this](float fraction, const char *name) {
        if (m_progressHandler)
            m_progressHandler(fraction, name);
    };

    report(0.0f, "Building bounding volume tree");
    delete m_triangleNormals;
    m_triangleNormals = new std::vector<Vector3>;
    m_triangleNormals->reserve(m_triangles->size());
    for (const auto &it: *m_triangles) {
        m_triangleNormals->push_back(
            Vector3::normal((*m_vertices)[it[0]],
                (*m_vertices)[it[1]],
                (*m_vertices)[it[2]])
        );
    }

    double targetLength = m_targetEdgeLength > 0 ? m_targetEdgeLength : m_initialAverageEdgeLength;

    if (m_targetTriangleCount > 0) {
        double totalArea = 0.0;
        for (const auto &it: *m_triangles) {
            totalArea += Vector3::area((*m_vertices)[it[0]], (*m_vertices)[it[1]], (*m_vertices)[it[2]]);
        }
        double triangleArea = totalArea / m_targetTriangleCount;
        targetLength = std::sqrt(triangleArea / (0.86602540378 * 0.5));
    }

    double minTargetLength = 4.0 / 5.0 * targetLength;
    double maxTargetLength= 4.0 / 3.0 * targetLength;

    double minTargetLengthSquared = minTargetLength * minTargetLength;
    double maxTargetLengthSquared = maxTargetLength * maxTargetLength;

    // If smooth normal threshold is set, compute smooth normals and
    // subdivide the input mesh using PN Triangle evaluation so that
    // the projection step projects onto a smooth curved surface.
    if (m_smoothNormalDegrees > 0.0) {
        // Compute per-vertex smooth normals on the input mesh
        computeSmoothVertexNormals();

        // Set smooth normals on the halfedge mesh vertices
        IsotropicHalfedgeMesh::Vertex *vertex = m_halfedgeMesh->moveToNextVertex(nullptr);
        for (size_t vi = 0; vertex != nullptr && vi < m_smoothVertexNormals.size();
             vertex = m_halfedgeMesh->moveToNextVertex(vertex), ++vi) {
            vertex->_smoothNormal = m_smoothVertexNormals[vi];
        }

        // Subdivide the input mesh using PN Triangle evaluation
        subdivideMeshWithPNTriangles();

        // Build AABB tree from the subdivided (smooth) mesh
        m_triangleBoxes = new std::vector<AxisAlignedBoudingBox>(m_smoothTriangles.size());
        for (size_t i = 0; i < m_triangleBoxes->size(); ++i) {
            const auto &tri = m_smoothTriangles[i];
            for (size_t j = 0; j < 3; ++j)
                (*m_triangleBoxes)[i].update(m_smoothVertices[tri[j]]);
            (*m_triangleBoxes)[i].updateCenter();
        }
        std::vector<size_t> faceIndices;
        for (size_t i = 0; i < m_triangleBoxes->size(); ++i)
            faceIndices.push_back(i);
        AxisAlignedBoudingBox groupBox;
        for (const auto &i: faceIndices) {
            const auto &tri = m_smoothTriangles[i];
            for (size_t j = 0; j < 3; ++j)
                groupBox.update(m_smoothVertices[tri[j]]);
        }
        groupBox.updateCenter();
        delete m_axisAlignedBoundingBoxTree;
        m_axisAlignedBoundingBoxTree = new AxisAlignedBoudingBoxTree(m_triangleBoxes,
            faceIndices, groupBox);
    } else {
        buildAxisAlignedBoundingBoxTree();
    }
    
    // Apply per-vertex target edge lengths if provided
    if (m_vertexTargetEdgeLengths != nullptr) {
        IsotropicHalfedgeMesh::Vertex *vertex = m_halfedgeMesh->moveToNextVertex(nullptr);
        for (size_t vi = 0; vertex != nullptr && vi < m_vertexTargetEdgeLengths->size();
             vertex = m_halfedgeMesh->moveToNextVertex(vertex), ++vi) {
            vertex->targetEdgeLength = (*m_vertexTargetEdgeLengths)[vi];
        }
    }

    if (m_pinnedVertices != nullptr && !m_pinnedVertices->empty()) {
        std::vector<char> pinned(m_vertices->size(), 0);
        for (size_t v : *m_pinnedVertices)
            if (v < pinned.size())
                pinned[v] = 1;
        IsotropicHalfedgeMesh::Vertex *vertex = m_halfedgeMesh->moveToNextVertex(nullptr);
        for (size_t vi = 0; vertex != nullptr && vi < pinned.size();
             vertex = m_halfedgeMesh->moveToNextVertex(vertex), ++vi) {
            vertex->pinned = pinned[vi] != 0;
        }
    }

    report(0.15f, "Splitting long edges");
    bool skipSplitOnce = true;
    // The edges are marked before the first split, so their halves inherit
    // them, and so are the corners, on the input's own chains.
    m_halfedgeMesh->collapseHardStubs = m_collapseHardStubs;
    m_halfedgeMesh->markFeatureEdges(m_featureEdges, m_featureEdgeFlags);
    m_halfedgeMesh->featureCorners();
    buildFeatureSegmentTree();
    splitLongEdges(maxTargetLengthSquared);
    m_halfedgeMesh->featureBoundaries();
    
    // The five passes below repeat once per iteration, so the remaining 0.25..1
    // splits evenly across all of them.
    const size_t passCount = iteration * 5;
    size_t pass = 0;
    const auto reportPass = [&](const char *name) {
        report(0 == passCount ? 1.0f : 0.25f + 0.75f * (float)pass++ / passCount, name);
    };

    for (size_t i = 0; i < iteration; ++i) {
        //std::cout << "iteration:" << i << std::endl;
        reportPass("Splitting long edges");
        if (skipSplitOnce) {
            skipSplitOnce = false;
        } else {
            //std::cout << "Split long edges" << std::endl;
            splitLongEdges(maxTargetLengthSquared);
        }
        //std::cout << "Collapse short edges" << std::endl;
        reportPass("Collapsing short edges");
        collapseShortEdges(minTargetLengthSquared, maxTargetLengthSquared);
        snapHardStubSurvivors();
        //std::cout << "Flip edges" << std::endl;
        reportPass("Flipping edges");
        flipEdges();
        //std::cout << "Shift vertices" << std::endl;
        reportPass("Shifting vertices");
        shiftVertices();
        //std::cout << "Project vertices" << std::endl;
        reportPass("Projecting vertices");
        projectVertices();

    }

    // Research (Quadami, TODO 5.7, setCollapseHardStubs): the last shift can
    // leave a stub on a hard line; collapseEdge takes only those here (it
    // refuses every other hard edge this short pass offers).
    if (m_collapseHardStubs)
        collapseHardStubs(targetLength);
    snapHardStubSurvivors();
    if (m_collapseHardStubs && m_snapHardLines) {
        for (IsotropicHalfedgeMesh::Vertex *vertex = m_halfedgeMesh->moveToNextVertex(nullptr);
                nullptr != vertex;
                vertex = m_halfedgeMesh->moveToNextVertex(vertex)) {
            if (!vertex->featured && !vertex->featureCorner && !vertex->pinned
                    && m_halfedgeMesh->isSmoothHardChainVertex(vertex))
                projectOntoFeatureChain(vertex);
        }
    }

    // A face with two feature edges locks the field to one of them only,
    // and the parameterization folds next to it (TODO 2.5: a prism with
    // 45 degree corners, 276 of T's triangles flipped at 1k quads, 2 with
    // the split); its third edge is split instead.
    const std::vector<IsotropicHalfedgeMesh::Vertex *> added = m_halfedgeMesh->splitFacesOnTwoFeatureEdges();
    if (!added.empty()) {
        m_halfedgeMesh->updateTriangleNormals();
        m_halfedgeMesh->updateVertexNormals();
        for (IsotropicHalfedgeMesh::Vertex *vertex: added)
            projectVertex(vertex);
    }
    if (nullptr != std::getenv("AUTOREMESHER_GUIDE_RINGS_DEBUG")) {
        m_halfedgeMesh->reportHardStubs(targetLength, 0.4);
        reportHardLineOffsets(targetLength);
    }
    report(1.0f, "");
    
    //std::cout << "Done" << std::endl;
}

void IsotropicRemesher::splitLongEdges(double maxEdgeLengthSquared)
{
    for (IsotropicHalfedgeMesh::Face *face = m_halfedgeMesh->moveToNextFace(nullptr);
            nullptr != face;
            ) {
        const auto &startHalfedge = face->halfedge;
        face = m_halfedgeMesh->moveToNextFace(face);
        IsotropicHalfedgeMesh::Halfedge *halfedge = startHalfedge;
        do {
            const auto &nextHalfedge = halfedge->nextHalfedge;
            double lengthSquared = (halfedge->startVertex->position - nextHalfedge->startVertex->position).lengthSquared();
            double edgeMaxLenSq = maxEdgeLengthSquared;
            double t0 = halfedge->startVertex->targetEdgeLength;
            double t1 = nextHalfedge->startVertex->targetEdgeLength;
            if (t0 > 0.0 && t1 > 0.0) {
                double edgeTarget = (t0 + t1) * 0.5;
                edgeMaxLenSq = std::pow(4.0 / 3.0 * edgeTarget, 2);
            }
            if (lengthSquared > edgeMaxLenSq) {
                m_halfedgeMesh->breakEdge(halfedge);
                break;
            }
            halfedge = nextHalfedge;
        } while (halfedge != startHalfedge);
    }
}

IsotropicHalfedgeMesh *IsotropicRemesher::remeshedHalfedgeMesh()
{
    return m_halfedgeMesh;
}

void IsotropicRemesher::collapseShortEdges(double minEdgeLengthSquared, double maxEdgeLengthSquared)
{
    for (IsotropicHalfedgeMesh::Face *face = m_halfedgeMesh->moveToNextFace(nullptr);
            nullptr != face;
            ) {
        if (face->removed) {
            face = m_halfedgeMesh->moveToNextFace(face);
            continue;
        }
        size_t f = face->debugIndex;
        const auto &startHalfedge = face->halfedge;
        face = m_halfedgeMesh->moveToNextFace(face);
        IsotropicHalfedgeMesh::Halfedge *halfedge = startHalfedge;
        size_t loopCount = 0;
        do {
            const auto &nextHalfedge = halfedge->nextHalfedge;
            double lengthSquared = (halfedge->startVertex->position - nextHalfedge->startVertex->position).lengthSquared();
            double edgeMinLenSq = minEdgeLengthSquared;
            double edgeMaxLenSq = maxEdgeLengthSquared;
            double t0 = halfedge->startVertex->targetEdgeLength;
            double t1 = nextHalfedge->startVertex->targetEdgeLength;
            if (t0 > 0.0 && t1 > 0.0) {
                double edgeTarget = (t0 + t1) * 0.5;
                edgeMinLenSq = std::pow(4.0 / 5.0 * edgeTarget, 2);
                edgeMaxLenSq = std::pow(4.0 / 3.0 * edgeTarget, 2);
            }
            if (lengthSquared < edgeMinLenSq) {
                if (!halfedge->startVertex->featured && !nextHalfedge->startVertex->featured &&
                        !halfedge->startVertex->pinned && !nextHalfedge->startVertex->pinned) {
                    if (m_halfedgeMesh->collapseEdge(halfedge, edgeMaxLenSq)) {
                        break;
                    }
                }
            }
            halfedge = nextHalfedge;
        } while (halfedge != startHalfedge);
    }
}

void IsotropicRemesher::snapHardStubSurvivors()
{
    // A stub collapses to its midpoint, and a vertex of a hard line on a
    // smooth surface is projected onto the surface only (projectVertex), so
    // every collapse left the line a little off the input's: over the stubs
    // of a decimated island the guide ended 0.07 output edges farther from
    // the drawn line (session log 2026-11-28).
    if (m_snapHardStubs) {
        for (IsotropicHalfedgeMesh::Vertex *vertex : m_halfedgeMesh->hardStubSurvivors) {
            if (vertex->removed || vertex->featured || vertex->featureCorner || vertex->pinned)
                continue;
            ++m_stubSurvivors;
            const Vector3 before = vertex->position;
            if (projectOntoFeatureChain(vertex)) {
                ++m_stubSurvivorsMoved;
                m_stubSurvivorMove += (vertex->position - before).length();
            }
        }
    }
    m_halfedgeMesh->hardStubSurvivors.clear();
}

void IsotropicRemesher::collapseHardStubs(double targetLength)
{
    for (IsotropicHalfedgeMesh::Face *face = m_halfedgeMesh->moveToNextFace(nullptr);
            nullptr != face;
            ) {
        if (face->removed) {
            face = m_halfedgeMesh->moveToNextFace(face);
            continue;
        }
        IsotropicHalfedgeMesh::Halfedge *startHalfedge = face->halfedge;
        face = m_halfedgeMesh->moveToNextFace(face);
        IsotropicHalfedgeMesh::Halfedge *halfedge = startHalfedge;
        do {
            IsotropicHalfedgeMesh::Halfedge *nextHalfedge = halfedge->nextHalfedge;
            IsotropicHalfedgeMesh::Vertex *start = halfedge->startVertex;
            IsotropicHalfedgeMesh::Vertex *end = nextHalfedge->startVertex;
            if (halfedge->feature && halfedge->hard() && !start->featured && !end->featured &&
                    !start->pinned && !end->pinned) {
                double target = targetLength;
                if (start->targetEdgeLength > 0.0 && end->targetEdgeLength > 0.0)
                    target = 0.5 * (start->targetEdgeLength + end->targetEdgeLength);
                if ((start->position - end->position).length() < 0.4 * target &&
                        m_halfedgeMesh->collapseEdge(halfedge, std::pow(4.0 / 3.0 * target, 2)))
                    break;
            }
            halfedge = nextHalfedge;
        } while (halfedge != startHalfedge);
    }
}

bool IsotropicRemesher::isFlatEar(IsotropicHalfedgeMesh::Halfedge *third)
{
    // Only where the line runs through a smooth surface, the way
    // relaxSmoothHardChains judges it, but against the faces around the ear
    // (across its two hard sides and its third side), not the ear itself,
    // which may already lie flat.  An ear at a crease corner is the shape.
    IsotropicHalfedgeMesh::Vertex *apex = third->previousHalfedge->startVertex;
    if (apex->featured)
        return false;
    const IsotropicHalfedgeMesh::Halfedge *across[3] = { third->oppositeHalfedge,
        third->nextHalfedge->oppositeHalfedge, third->previousHalfedge->oppositeHalfedge };
    Vector3 normals[3];
    for (int i = 0; i < 3; ++i) {
        const IsotropicHalfedgeMesh::Halfedge *e = across[i];
        if (nullptr == e)
            return false;
        normals[i] = Vector3::normal(e->previousHalfedge->startVertex->position,
            e->startVertex->position, e->nextHalfedge->startVertex->position);
    }
    return Vector3::dotProduct(normals[0], normals[1]) >= IsotropicHalfedgeMesh::kMinSmoothChainNormalDot
        && Vector3::dotProduct(normals[0], normals[2]) >= IsotropicHalfedgeMesh::kMinSmoothChainNormalDot
        && Vector3::dotProduct(normals[1], normals[2]) >= IsotropicHalfedgeMesh::kMinSmoothChainNormalDot;
}

void IsotropicRemesher::flipChainEars()
{
    // A triangle with two hard sides (an ear) is a bend of a hard line that
    // took two edges of one input triangle: a guide or mark drawn along a
    // zigzag of input edges.  Hard edges never flip, and once the line is
    // straightened (relaxSmoothHardChains) the ear lies flat along it, with
    // all three corners on one isoline of the cover: a degenerate map
    // triangle at every such bend (head with guides: 26-38 per run).
    // Flipping its third side removes it.
    for (IsotropicHalfedgeMesh::Face *face = m_halfedgeMesh->moveToNextFace(nullptr);
            nullptr != face;
            face = m_halfedgeMesh->moveToNextFace(face)) {
        if (face->removed)
            continue;
        IsotropicHalfedgeMesh::Halfedge *halfedge = face->halfedge;
        do {
            // halfedge is the third side when the other two are hard.
            if (!halfedge->hard() && nullptr != halfedge->oppositeHalfedge
                    && halfedge->nextHalfedge->hard() && halfedge->previousHalfedge->hard()) {
                if (isFlatEar(halfedge))
                    m_halfedgeMesh->flipEdge(halfedge, true);
                break;
            }
            halfedge = halfedge->nextHalfedge;
        } while (halfedge != face->halfedge);
    }
}

void IsotropicRemesher::flipEdges()
{
    flipChainEars();
    for (IsotropicHalfedgeMesh::Face *face = m_halfedgeMesh->moveToNextFace(nullptr); 
            nullptr != face; 
            ) {
        const auto &startHalfedge = face->halfedge;
        face = m_halfedgeMesh->moveToNextFace(face);
        IsotropicHalfedgeMesh::Halfedge *halfedge = startHalfedge;
        do {
            const auto &nextHalfedge = halfedge->nextHalfedge;
            if (nullptr != halfedge->oppositeHalfedge) {
                //if (!halfedge->startVertex->featured && !nextHalfedge->startVertex->featured) {
                    // A pinned tip keeps a fan fine enough that its edges do
                    // not read as creases (a valence-4 fan around Blender's
                    // default cone apex turns 84 to 90 degrees per edge).
                    if ((halfedge->startVertex->pinned &&
                                m_halfedgeMesh->vertexValence(halfedge->startVertex) <= IsotropicHalfedgeMesh::pinnedMinimumValence) ||
                            (nextHalfedge->startVertex->pinned &&
                                m_halfedgeMesh->vertexValence(nextHalfedge->startVertex) <= IsotropicHalfedgeMesh::pinnedMinimumValence)) {
                        halfedge = nextHalfedge;
                        continue;
                    }
                    if (m_halfedgeMesh->flipEdge(halfedge)) {
                        break;
                    }
                //}
            }
            halfedge = nextHalfedge;
        } while (halfedge != startHalfedge);
    }
}

void IsotropicRemesher::shiftVertices()
{
    m_halfedgeMesh->updateVertexValences();
    m_halfedgeMesh->updateTriangleNormals();
    m_halfedgeMesh->updateVertexNormals();
    
    relaxSmoothHardChains();
    for (IsotropicHalfedgeMesh::Vertex *vertex = m_halfedgeMesh->moveToNextVertex(nullptr); 
            nullptr != vertex;
            vertex = m_halfedgeMesh->moveToNextVertex(vertex)) {
        //if (vertex->featured)
        //    continue;
        if (vertex->pinned)
            continue;
        m_halfedgeMesh->relaxVertex(vertex);
    }
}

void IsotropicRemesher::relaxSmoothHardChains()
{
    // Hard lines on a smooth surface (isSmoothHardChainVertex) straighten
    // like a 1D curve: Taubin smoothing along each line, so a zigzag of
    // input edges evens out over several edges without the line shrinking.
    // Each move stays in the vertex's tangent plane and is skipped where it
    // would fold or degenerate a face; projectVertices then puts the vertex
    // back on the surface. Corners, ends, crossings and creases stay where
    // they are.
    struct ChainVertex
    {
        IsotropicHalfedgeMesh::Vertex *vertex;
        IsotropicHalfedgeMesh::Vertex *first;
        IsotropicHalfedgeMesh::Vertex *second;
    };
    std::vector<ChainVertex> chain;
    for (IsotropicHalfedgeMesh::Vertex *vertex = m_halfedgeMesh->moveToNextVertex(nullptr);
            nullptr != vertex;
            vertex = m_halfedgeMesh->moveToNextVertex(vertex)) {
        ChainVertex item = {vertex, nullptr, nullptr};
        if (m_halfedgeMesh->isSmoothHardChainVertex(vertex, &item.first, &item.second))
            chain.push_back(item);
    }
    if (chain.empty())
        return;
    std::vector<Vector3> targets(chain.size());
    // Research (Quadami, TODO 5.7): AUTOREMESHER_GUIDE_SMOOTH_ROUNDS sets the
    // rounds, AUTOREMESHER_GUIDE_SMOOTH=laplace drops the inflate step. A
    // guide drawn on an input coarser than T zigzags over several of T's
    // edges, and four Taubin rounds leave waves that long as they are.
    size_t rounds = kHardChainSmoothingRounds;
    if (const char *text = std::getenv("AUTOREMESHER_GUIDE_SMOOTH_ROUNDS"))
        rounds = (size_t)std::max(0, std::atoi(text));
    const char *kind = std::getenv("AUTOREMESHER_GUIDE_SMOOTH");
    const bool laplace = nullptr != kind && std::string("laplace") == kind;
    for (size_t round = 0; round < 2 * rounds; ++round) {
        const double factor = 0 == round % 2 || laplace ? 0.5 : -0.53;
        for (size_t i = 0; i < chain.size(); ++i) {
            const ChainVertex &item = chain[i];
            Vector3 move = (item.first->position + item.second->position) * 0.5 - item.vertex->position;
            move = move - item.vertex->_normal * Vector3::dotProduct(move, item.vertex->_normal);
            targets[i] = item.vertex->position + move * factor;
        }
        for (size_t i = 0; i < chain.size(); ++i) {
            const Vector3 &target = targets[i];
            if (target.containsNan() || target.containsInf())
                continue;
            m_halfedgeMesh->moveVertexIfValid(chain[i].vertex, target);
        }
    }
}

void IsotropicRemesher::projectVertices()
{
    for (IsotropicHalfedgeMesh::Vertex *vertex = m_halfedgeMesh->moveToNextVertex(nullptr);
            nullptr != vertex;
            vertex = m_halfedgeMesh->moveToNextVertex(vertex)) {
        projectVertex(vertex);
    }
}

void IsotropicRemesher::projectVertex(IsotropicHalfedgeMesh::Vertex *vertex)
{
    // Use subdivided (smooth) mesh data for projection when available
    const std::vector<Vector3> *projVertices = m_smoothVertices.empty() ? m_vertices : &m_smoothVertices;
    const std::vector<std::vector<size_t>> *projTriangles = m_smoothTriangles.empty() ? m_triangles : &m_smoothTriangles;
    const std::vector<Vector3> *projNormals = m_smoothTriangleNormals.empty() ? m_triangleNormals : &m_smoothTriangleNormals;

    if (vertex->featured || vertex->featureCorner || vertex->pinned)
        return;

    const auto &startHalfedge = vertex->firstHalfedge;
    if (nullptr == startHalfedge)
        return;

    // A chain vertex goes onto the input's chain, any other vertex on a
    // feature edge stays; a vertex of a hard line on a smooth surface goes
    // onto the surface, as the line is straightened (relaxSmoothHardChains).
    if (m_halfedgeMesh->featureDegree(vertex) > 0 && !m_halfedgeMesh->isSmoothHardChainVertex(vertex)) {
        if (m_halfedgeMesh->isChainVertex(vertex))
            projectOntoFeatureChain(vertex);
        return;
    }

    AxisAlignedBoudingBox box;
    box.update(vertex->position);

    IsotropicHalfedgeMesh::Halfedge *loopHalfedge = startHalfedge;
    do {
        box.update(loopHalfedge->nextHalfedge->startVertex->position);
        if (nullptr == loopHalfedge->oppositeHalfedge) {
            loopHalfedge = startHalfedge;
            do {
                box.update(loopHalfedge->previousHalfedge->startVertex->position);
                loopHalfedge = loopHalfedge->previousHalfedge->oppositeHalfedge;
                if (nullptr == loopHalfedge)
                    break;
            } while (loopHalfedge != startHalfedge);
            break;
        }
        loopHalfedge = loopHalfedge->oppositeHalfedge->nextHalfedge;
    } while (loopHalfedge != startHalfedge);

    // Member buffers reused across calls (Quadami): allocating them per
    // vertex cost about as much as the projection itself.
    std::vector<size_t> &candidates = m_projectionCandidates;
    std::vector<std::pair<Vector3, double>> &hits = m_projectionHits;
    candidates.clear();
    m_axisAlignedBoundingBoxTree->queryBox(box, &candidates);

    hits.clear();

    auto boundingBoxSize = box.upperBound() - box.lowerBound();
    Vector3 segment = vertex->_normal * (boundingBoxSize[0] + boundingBoxSize[1] + boundingBoxSize[2]);
    for (const size_t triangleIndex: candidates) {
        // The segment runs both ways along the normal and reaches well
        // past the one ring, so on thin parts it also hits the surface
        // facing the other way. Landing there tears the neighborhood open.
        if (Vector3::dotProduct((*projNormals)[triangleIndex], vertex->_normal) <= 0)
            continue;
        const auto &triangle = (*projTriangles)[triangleIndex];
        const Vector3 trianglePositions[3] = {
            (*projVertices)[triangle[0]],
            (*projVertices)[triangle[1]],
            (*projVertices)[triangle[2]]
        };
        Vector3 intersection;
        if (Vector3::intersectSegmentAndPlane(vertex->position - segment, vertex->position + segment,
                trianglePositions[0],
                (*projNormals)[triangleIndex],
                &intersection)) {
            Vector3 normals[3];
            for (size_t i = 0; i < 3; ++i) {
                size_t j = (i + 1) % 3;
                normals[i] = Vector3::normal(intersection, trianglePositions[i], trianglePositions[j]);
            }
            if (Vector3::dotProduct(normals[0], normals[1]) > 0 &&
                    Vector3::dotProduct(normals[0], normals[2]) > 0) {
                hits.push_back({intersection, (vertex->position - intersection).lengthSquared()});
            }
        }
    }

    if (!hits.empty()) {
        vertex->position = std::min_element(hits.begin(), hits.end(), [](const std::pair<Vector3, double> &first,
                const std::pair<Vector3, double> &second) {
            return first.second < second.second;
        })->first;
    }
}

void IsotropicRemesher::buildFeatureSegmentTree()
{
    delete m_featureSegmentTree;
    m_featureSegmentTree = nullptr;
    m_featureSegmentBoxes.clear();
    m_featureSegments = m_halfedgeMesh->featureSegments();
    if (m_featureSegments.empty())
        return;
    m_featureSegmentBoxes.resize(m_featureSegments.size());
    std::vector<size_t> segmentIndices(m_featureSegments.size());
    AxisAlignedBoudingBox groupBox;
    for (size_t i = 0; i < m_featureSegments.size(); ++i) {
        for (const Vector3 &end : { m_featureSegments[i].first, m_featureSegments[i].second }) {
            m_featureSegmentBoxes[i].update(end);
            groupBox.update(end);
        }
        m_featureSegmentBoxes[i].updateCenter();
        segmentIndices[i] = i;
    }
    groupBox.updateCenter();
    m_featureSegmentTree = new AxisAlignedBoudingBoxTree(&m_featureSegmentBoxes, segmentIndices, groupBox);
}

bool IsotropicRemesher::projectOntoFeatureChain(IsotropicHalfedgeMesh::Vertex *vertex)
{
    Vector3 nearest;
    return nearestOnFeatureChain(vertex, &nearest) && m_halfedgeMesh->moveVertexIfValid(vertex, nearest);
}

void IsotropicRemesher::reportHardLineOffsets(double targetLength)
{
    std::vector<double> offsets;
    size_t unmatched = 0;
    for (IsotropicHalfedgeMesh::Vertex *vertex = m_halfedgeMesh->moveToNextVertex(nullptr);
            nullptr != vertex;
            vertex = m_halfedgeMesh->moveToNextVertex(vertex)) {
        if (!m_halfedgeMesh->isSmoothHardChainVertex(vertex))
            continue;
        Vector3 nearest;
        if (nearestOnFeatureChain(vertex, &nearest))
            offsets.push_back((nearest - vertex->position).length() / targetLength);
        else
            ++unmatched;
    }
    std::sort(offsets.begin(), offsets.end());
    const auto at = [&](double share) {
        return offsets.empty() ? 0.0 : offsets[std::min(offsets.size() - 1, (size_t)(share * offsets.size()))];
    };
    std::cerr << "guide line offsets: " << offsets.size() << " smooth hard vertices, off the input line median "
        << at(0.5) << " p95 " << at(0.95) << " max " << at(1.0) << " of target, no line found " << unmatched
        << "; stub survivors " << m_stubSurvivors << ", moved onto the line " << m_stubSurvivorsMoved
        << ", mean move " << (m_stubSurvivorsMoved > 0 ? m_stubSurvivorMove / m_stubSurvivorsMoved / targetLength : 0.0)
        << " of target" << std::endl;
}

bool IsotropicRemesher::nearestOnFeatureChain(IsotropicHalfedgeMesh::Vertex *vertex, Vector3 *nearestPoint)
{
    if (nullptr == m_featureSegmentTree)
        return false;
    IsotropicHalfedgeMesh::Vertex *chainNeighbors[2] = { nullptr, nullptr };
    if (2 != m_halfedgeMesh->featureDegree(vertex, &chainNeighbors[0], &chainNeighbors[1]))
        return false;
    Vector3 tangent = chainNeighbors[1]->position - chainNeighbors[0]->position;
    if (tangent.isZero())
        return false;
    tangent.normalize();

    // Segments of the vertex's own input chain within the longer chain
    // edge, running within 60 degrees of the chain's direction here.  A
    // segment of another chain can be closer (the other side of a thin
    // ridge, the other edge of an acute corner); snapping onto it put two
    // chain vertices 1e-8 apart on the sculpt set, and the curvature of
    // that edge flattened the whole island's sizing field.
    const size_t chain = m_halfedgeMesh->vertexFeatureChain(vertex);
    const double reach = std::max((chainNeighbors[0]->position - vertex->position).length(),
        (chainNeighbors[1]->position - vertex->position).length());
    std::vector<AxisAlignedBoudingBox> queryBox(1);
    queryBox[0].update(vertex->position - Vector3(reach, reach, reach));
    queryBox[0].update(vertex->position + Vector3(reach, reach, reach));
    queryBox[0].updateCenter();
    AxisAlignedBoudingBoxTree queryTree(&queryBox, { 0 }, queryBox[0]);
    std::vector<std::pair<size_t, size_t>> pairs;
    m_featureSegmentTree->test(m_featureSegmentTree->root(), queryTree.root(), &queryBox, &pairs);

    bool found = false;
    double nearestDistanceSquared = 0.0;
    Vector3 nearest;
    for (const auto &it: pairs) {
        if (m_featureSegments[it.first].chain != chain)
            continue;
        const Vector3 &a = m_featureSegments[it.first].first;
        const Vector3 &b = m_featureSegments[it.first].second;
        const Vector3 segment = b - a;
        const double lengthSquared = segment.lengthSquared();
        if (lengthSquared <= 0.0)
            continue;
        if (std::abs(Vector3::dotProduct(segment, tangent)) < 0.5 * std::sqrt(lengthSquared))
            continue;
        const double t = std::max(0.0, std::min(1.0, Vector3::dotProduct(vertex->position - a, segment) / lengthSquared));
        const Vector3 point = a + segment * t;
        const double distanceSquared = (point - vertex->position).lengthSquared();
        if (!found || distanceSquared < nearestDistanceSquared) {
            found = true;
            nearestDistanceSquared = distanceSquared;
            nearest = point;
        }
    }
    if (!found)
        return false;
    *nearestPoint = nearest;
    return true;
}
