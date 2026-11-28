/*
 *  Copyright (c) 2020 Jeremy HU <jeremy-at-dust3d dot org>. All rights reserved. 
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
#ifndef AUTO_REMESHER_ISOTROPIC_REMESHER_H
#define AUTO_REMESHER_ISOTROPIC_REMESHER_H
#include <AutoRemesher/FeatureEdges>
#include <AutoRemesher/Progress>
#include <AutoRemesher/Vector3>
#include <utility>
#include <vector>

namespace AutoRemesher {

class IsotropicRemesher {
public:
    IsotropicRemesher(const std::vector<Vector3>& vertices,
        const std::vector<std::vector<size_t>>& triangles)
        : m_vertices(vertices)
        , m_triangles(triangles)
    {
    }

    // Vertices of the input the remesh keeps where they are (conical tips):
    // never relaxed, projected or collapsed.
    void setPinnedVertices(const std::vector<size_t>* pinnedVertices)
    {
        m_pinnedVertices = pinnedVertices;
    }

    void setVertexTargetEdgeLengths(const std::vector<double>* targetLengths)
    {
        m_vertexTargetEdgeLengths = targetLengths;
    }

    void setTargetEdgeLength(double edgeLength)
    {
        m_targetEdgeLength = edgeLength;
    }

    // The input's sharp edges (classifySharpEdges).  The remesh keeps them
    // as edge chains on the input's creases (TODO 2.5), and featureEdges()
    // is the same chains in the result.
    void setFeatureEdges(const FeatureEdgeSet& featureEdges)
    {
        m_featureEdges = featureEdges;
    }

    void setSmoothNormalDegrees(double degrees)
    {
        m_smoothNormalDegrees = degrees;
    }

    // Research (TODO 5.7): the remesh also collapses the stubs of hard lines
    // (guides) that its rules refuse, see the vendored remesher.
    void setCollapseHardStubs(bool collapse)
    {
        m_collapseHardStubs = collapse;
    }

    // Research (TODO 5.7): the vertex such a collapse leaves goes back onto
    // the input's line.
    void setSnapHardStubs(bool snap)
    {
        m_snapHardStubs = snap;
    }

    // Research (TODO 5.7): where stubs collapse, every vertex of a guide goes
    // onto the input's line after the last pass.
    void setSnapHardLines(bool snap)
    {
        m_snapHardLines = snap;
    }

    void setProgressHandler(ProgressHandler progressHandler)
    {
        m_progressHandler = std::move(progressHandler);
    }

    const std::vector<Vector3>& remeshedVertices()
    {
        return m_remeshedVertices;
    }

    const std::vector<std::vector<size_t>>& remeshedTriangles()
    {
        return m_remeshedTriangles;
    }

    // The input's feature edges as edges of the result: split into pieces,
    // collapsed only along their chains, never flipped.
    const FeatureEdgeSet& featureEdges() const
    {
        return m_remeshedFeatureEdges;
    }

    bool remesh();

    void debugExportObj(const char* filename);

private:
    std::vector<Vector3> m_vertices;
    std::vector<std::vector<size_t>> m_triangles;
    const std::vector<size_t>* m_pinnedVertices = nullptr;
    const std::vector<double>* m_vertexTargetEdgeLengths = nullptr;
    double m_targetEdgeLength = 0;
    FeatureEdgeSet m_featureEdges;
    double m_smoothNormalDegrees = 0.0;
    bool m_collapseHardStubs = false;
    bool m_snapHardStubs = false;
    bool m_snapHardLines = false;
    int m_remeshIterations = 3;
    ProgressHandler m_progressHandler;
    std::vector<Vector3> m_remeshedVertices;
    std::vector<std::vector<size_t>> m_remeshedTriangles;
    FeatureEdgeSet m_remeshedFeatureEdges;
};

}

#endif
