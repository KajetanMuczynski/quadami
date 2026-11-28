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
#ifndef ISOTROPIC_REMESHER_H
#define ISOTROPIC_REMESHER_H
#include <cmath>
#include <functional>
#include <utility>
#include <vector>
#include "vector3.h"
#include "axisalignedboundingboxtree.h"
#include "axisalignedboundingbox.h"
#include "isotropichalfedgemesh.h"

class IsotropicRemesher
{
public:
    IsotropicRemesher(const std::vector<Vector3> *vertices,
            const std::vector<std::vector<size_t>> *triangles);
    ~IsotropicRemesher();
    double initialAverageEdgeLength();
    // Feature edges of the input, as pairs of input vertex indices with a
    // flags byte each (kept as they are).  The remesh keeps them as edge
    // chains (TODO 2.5): never flipped, collapsed only along the chain, chain
    // vertices slide along it and are projected onto the input's chain,
    // corners stay where they are.
    void setFeatureEdges(const std::vector<std::pair<size_t, size_t>> &edges,
        const std::vector<unsigned char> &flags);
    void setTargetEdgeLength(double edgeLength);
    void setVertexTargetEdgeLengths(const std::vector<double> *targetLengths);
    void setPinnedVertices(const std::vector<size_t> *pinnedVertices);
    void setTargetTriangleCount(size_t triangleCount);
    void setSmoothNormalDegrees(double degrees);
    // Research (Quadami, TODO 5.7): collapse the stubs of hard lines (see
    // IsotropicHalfedgeMesh::collapseHardStubs).
    void setCollapseHardStubs(bool collapse) { m_collapseHardStubs = collapse; }
    // Research (Quadami, TODO 5.7): the vertex a stub's collapse leaves goes
    // back onto the input's line (snapHardStubSurvivors).
    void setSnapHardStubs(bool snap) { m_snapHardStubs = snap; }
    // Research (Quadami, TODO 5.7): where stubs collapse, every vertex of a
    // hard line on a smooth surface goes onto the input's line after the
    // last pass (the upper bound of what moving vertices can win back).
    void setSnapHardLines(bool snap) { m_snapHardLines = snap; }
    // Reports 0..1 across remesh(), which is otherwise a long silent stretch of
    // the pipeline. `name` labels the pass that is starting.
    void setProgressHandler(std::function<void(float, const char *)> handler)
    {
        m_progressHandler = std::move(handler);
    }
    void remesh(size_t iteration);
    IsotropicHalfedgeMesh *remeshedHalfedgeMesh();
    
private:
    // Taubin rounds (one shrink, one inflate step each) per shiftVertices.
    static const size_t kHardChainSmoothingRounds = 4;
    const std::vector<Vector3> *m_vertices = nullptr;
    const std::vector<std::vector<size_t>> *m_triangles = nullptr;
    std::vector<Vector3> *m_triangleNormals = nullptr;
    IsotropicHalfedgeMesh *m_halfedgeMesh = nullptr;
    std::vector<AxisAlignedBoudingBox> *m_triangleBoxes = nullptr;
    AxisAlignedBoudingBoxTree *m_axisAlignedBoundingBoxTree = nullptr;
    std::vector<size_t> m_projectionCandidates;
    std::vector<std::pair<Vector3, double>> m_projectionHits;
    std::vector<std::pair<size_t, size_t>> m_featureEdges;
    std::vector<unsigned char> m_featureEdgeFlags;
    std::vector<IsotropicHalfedgeMesh::FeatureSegment> m_featureSegments;
    std::vector<AxisAlignedBoudingBox> m_featureSegmentBoxes;
    AxisAlignedBoudingBoxTree *m_featureSegmentTree = nullptr;
    double m_targetEdgeLength = 0;
    double m_initialAverageEdgeLength = 0;
    size_t m_targetTriangleCount = 0;
    const std::vector<double> *m_vertexTargetEdgeLengths = nullptr;
    const std::vector<size_t> *m_pinnedVertices = nullptr;
    double m_smoothNormalDegrees = 0.0;
    bool m_collapseHardStubs = false;
    bool m_snapHardStubs = false;
    bool m_snapHardLines = false;
    std::vector<Vector3> m_smoothVertexNormals; // Per-vertex smooth normals (input)
    std::vector<Vector3> m_smoothVertices;      // Subdivided mesh vertices for AABB tree
    std::vector<std::vector<size_t>> m_smoothTriangles; // Subdivided mesh triangles
    std::vector<Vector3> m_smoothTriangleNormals; // Subdivided mesh normals
    std::function<void(float, const char *)> m_progressHandler;

    void computeSmoothVertexNormals();
    void subdivideMeshWithPNTriangles();
    static Vector3 pnTriangleEdgeMidpoint(const Vector3 &p1, const Vector3 &p2,
        const Vector3 &n1, const Vector3 &n2);

    void addTriagleToAxisAlignedBoundingBox(const std::vector<size_t> &triangle, AxisAlignedBoudingBox *box)
    {
        for (size_t i = 0; i < 3; ++i)
            box->update((*m_vertices)[triangle[i]]);
    }
    
    void splitLongEdges(double maxEdgeLength);
    void collapseShortEdges(double minEdgeLengthSquared, double maxEdgeLengthSquared);
    // Research (Quadami, TODO 5.7): collapses the stubs of hard lines left after the last pass.
    void collapseHardStubs(double targetLength);
    // Research (Quadami, TODO 5.7): puts the vertices that stub collapses left
    // onto the input's line.
    void snapHardStubSurvivors();
    void flipEdges();
    void flipChainEars();
    bool isFlatEar(IsotropicHalfedgeMesh::Halfedge *third);
    void shiftVertices();
    void relaxSmoothHardChains();
    void projectVertices();
    void projectVertex(IsotropicHalfedgeMesh::Vertex *vertex);
    void buildFeatureSegmentTree();
    bool projectOntoFeatureChain(IsotropicHalfedgeMesh::Vertex *vertex);
    // The point of the vertex's own input chain nearest to it.
    bool nearestOnFeatureChain(IsotropicHalfedgeMesh::Vertex *vertex, Vector3 *nearest);
    // Research (Quadami, TODO 5.7): what snapHardStubSurvivors did and how far
    // the hard lines' vertices sit from the input's lines, on stderr.
    void reportHardLineOffsets(double targetLength);
    size_t m_stubSurvivors = 0;
    size_t m_stubSurvivorsMoved = 0;
    double m_stubSurvivorMove = 0.0;
    void buildAxisAlignedBoundingBoxTree();
};

#endif
