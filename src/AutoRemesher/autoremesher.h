/*
 *  Copyright (c) 2020 Jeremy HU <jeremy-at-dust3d dot org>. All rights reserved. 
 *  Modifications Copyright (C) 2026 Quadami contributors, GPL-3.0-or-later (see LICENSE).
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
#ifndef AUTO_REMESHER_AUTO_REMESHER_H
#define AUTO_REMESHER_AUTO_REMESHER_H
#include <AutoRemesher/Diagnostics>
#include <AutoRemesher/FeatureEdges>
#include <AutoRemesher/Progress>
#include <AutoRemesher/Vector2>
#include <AutoRemesher/Vector3>
#include <atomic>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <utility>
#include <vector>

namespace AutoRemesher {

class IsotropicRemesher;
struct PreparedInput;

enum class ModelType {
    Organic,
    HardSurface
};

typedef void (*AutoRemesherProgressHandler)(void* tag, float progress, const char* status);

// Triangles per output quad in the mesh T that the cross field and the
// parametrization are solved on, counted before stage 3 refines curved
// regions.  The quad count does not depend on it; a finer T gives cleaner
// quads and takes longer.  Fast is the resolution the core always used.
// Quality is the knee of the corpus sweep in TODO 2.15.
const double FastTrianglesPerQuad = 2.0;
const double QualityTrianglesPerQuad = 4.5;

class AutoRemesher {
public:
    AutoRemesher(const std::vector<Vector3>& vertices,
        const std::vector<std::vector<size_t>>& triangles)
        : m_vertices(vertices)
        , m_triangles(triangles)
    {
    }

    AutoRemesher(std::vector<Vector3>&& vertices,
        std::vector<std::vector<size_t>>&& triangles)
        : m_vertices(std::move(vertices))
        , m_triangles(std::move(triangles))
    {
    }

    void setTargetTriangleCount(size_t targetTriangleCount)
    {
        m_targetTriangleCount = targetTriangleCount;
    }

    void setScaling(double scaling)
    {
        m_scaling = scaling;
    }

    // See FastTrianglesPerQuad.
    void setTrianglesPerQuad(double trianglesPerQuad)
    {
        m_trianglesPerQuad = trianglesPerQuad;
    }

    void setProgressHandler(AutoRemesherProgressHandler progressHandler)
    {
        m_progressHandler = progressHandler;
    }

    void setTag(void* tag)
    {
        m_tag = tag;
    }

    void setModelType(ModelType modelType)
    {
        m_modelType = modelType;
    }

    void setGradientAdaptivity(double adaptivity)
    {
        m_adaptivity = adaptivity;
    }

    void setSharpEdgeDegrees(double degrees)
    {
        m_sharpEdgeDegrees = degrees;
    }

    // As RemeshRequest::featureEdges: input vertex pairs the user marked,
    // kept as creases whatever their angle.
    void setMarkedEdges(std::vector<std::pair<size_t, size_t>> edges)
    {
        m_markedEdges = std::move(edges);
    }

    // Marked pairs that are not an edge of the cleaned input, so ignored.
    size_t ignoredMarkedEdgeCount() const
    {
        return m_ignoredMarkedEdgeCount;
    }
    // Islands whose marked edges were dropped: the run that followed them
    // folded more quads than the run without them.
    size_t markedEdgesDroppedIslandCount() const
    {
        return m_markedEdgesDroppedIslandCount;
    }
    // Islands that kept some chains of marks (guides, mark lines) and
    // dropped those next to which the run folded more quads than without.
    size_t markedEdgesPartlyDroppedIslandCount() const
    {
        return m_markedEdgesPartlyDroppedIslandCount;
    }
    // Islands remeshed again without their sharp edges: the run with them
    // changed the island's topology or lost most of its quads.
    size_t sharpEdgesDroppedIslandCount() const
    {
        return m_sharpEdgesDroppedIslandCount;
    }
    // Islands whose marks were not used: more than a quarter of the planned
    // quad edges would have to lie on them.
    size_t markedEdgesTooDenseIslandCount() const
    {
        return m_markedEdgesTooDenseIslandCount;
    }

    void setAnisotropy(double anisotropy)
    {
        m_anisotropy = anisotropy;
    }

    // As RemeshParameters::extractor: libQEx first, or our tracing only.
    void setUseQex(bool useQex)
    {
        m_useQex = useQex;
    }

    void setSmoothNormalDegrees(double degrees)
    {
        m_smoothNormalDegrees = degrees;
    }

    // As RemeshParameters::quadSmoothing: smooth the extracted quads along the
    // surface only (QuadExtractor::setTangentialSmoothing).
    void setTangentialQuadSmoothing(bool tangential)
    {
        m_tangentialQuadSmoothing = tangential;
    }

    // As RemeshParameters::quadSmoothing ThinPart: tangential only where the
    // surface is thinner than about a quad (QuadExtractor::setThinPartSmoothing).
    void setThinPartQuadSmoothing(bool thinPart)
    {
        m_thinPartQuadSmoothing = thinPart;
    }

    // As RemeshParameters::surfaceFit: move the vertices off the input onto
    // the quads' best fit to it (SurfaceProjector::fit()).
    void setSurfaceFit(bool fit)
    {
        m_surfaceFit = fit;
    }

    // Keep the intermediate meshes, UVs and extraction connections of every
    // island for the debug getters (decimatedVertices() and the like; read by
    // ar_bench and decimation_topology_test).  remesh() turns it off: on inputs with thousands of
    // islands these copies took a third of the peak memory.
    void setKeepPreviewData(bool keep)
    {
        m_keepPreviewData = keep;
    }

    // Run an island whose map lost a part again with the cones near the
    // part protected, and keep the better result (autoremesher.cpp,
    // keepPartsTriggerQuads).  On by default.
    void setKeepParts(bool keep)
    {
        m_keepParts = keep;
    }

    // Islands that were run again to keep a lost part, and those of them
    // whose second result was kept.
    size_t keepPartsRetriedIslandCount() const
    {
        return m_keepPartsRetriedIslandCount;
    }
    size_t keepPartsKeptIslandCount() const
    {
        return m_keepPartsKeptIslandCount;
    }

    // Run a separate island of at most a quarter of the area again at more
    // quads when it lost a part (a leaf, a leg thinner than a quad), and
    // keep the better result (autoremesher.cpp, maximumRaisedIslandShare).
    // On by default.
    void setRaiseIslands(bool raise)
    {
        m_raiseIslands = raise;
    }

    // Islands run again at more quads for a lost part, those of them whose
    // raised result was kept, and the quads the kept raises added.
    size_t islandRaiseTriedIslandCount() const
    {
        return m_islandRaiseTriedIslandCount;
    }
    size_t islandRaiseKeptIslandCount() const
    {
        return m_islandRaiseKeptIslandCount;
    }
    size_t islandRaiseAddedQuads() const
    {
        return m_islandRaiseAddedQuads;
    }

    // Islands over a quarter of the area that lost a quad or more of their
    // input (not raised; a ribbon inside an island), and those quads.
    size_t lostLargeIslandCount() const
    {
        return m_lostLargeIslandCount;
    }
    double lostLargeIslandQuads() const
    {
        return m_lostLargeIslandQuads;
    }

    // Untangle folded-over input triangles before remeshing (FoldRepair).
    void setRepairInputFolds(bool repair)
    {
        m_repairInputFolds = repair;
    }

    // With the fold repair: also lower needle tips where a fold cannot be
    // untangled (FoldRepair::Options::flattenSpikes).
    void setFlattenSpikes(bool flatten)
    {
        m_flattenSpikes = flatten;
    }

    // Asked at every progress point and at island and stage boundaries; once it
    // returns true the run stops and remesh() returns false with cancelled()
    // set.  Called from the island worker threads, so it must be thread-safe.
    void setCancelCheck(std::function<bool()> cancelCheck)
    {
        m_cancelCheck = std::move(cancelCheck);
    }

    bool cancelled() const
    {
        return m_cancelled;
    }

    size_t islandCount() const
    {
        return m_islandCount;
    }

    // Islands that went through the pipeline but contributed no faces, either
    // because a stage failed on them or because extraction found nothing.
    // Sliver islands left out before remeshing are not counted.
    // Islands remeshed on their envelope: more holes and handles than their
    // quads can hold.
    size_t envelopedIslandCount() const
    {
        return m_envelopedIslandCount;
    }
    size_t islandsWithoutOutput() const
    {
        return m_islandsWithoutOutput;
    }

    // One entry per input island, in island order: the island's slice of
    // remeshedVertices() and remeshedQuads(), which follow each other in the
    // same order, and whether the island was closed in the input (no boundary
    // or non-manifold edge).
    struct RemeshedIsland {
        size_t vertexCount = 0;
        size_t faceCount = 0;
        bool closedInput = false;
        // Twice the handle count (twiceHandleCount()) of the island's input
        // and of its output; -1 where it is not measured: an input with a
        // non-manifold edge has no genus to keep, an island without output
        // has nothing to compare.
        long long inputTwiceHandles = -1;
        long long outputTwiceHandles = -1;
        // The quads the island was asked for: its share of the target by
        // area, raised for a small island.
        double targetQuads = 0.0;
    };

    const std::vector<RemeshedIsland>& remeshedIslands() const
    {
        return m_remeshedIslands;
    }

    // Starts from `input` (inputcache.h), the state an earlier run of the
    // same input and fold settings reached before the target first mattered,
    // instead of the input given to the constructor; its arrays are moved
    // out.  The constructor's input is then unused and may be empty.
    void setPreparedInput(std::shared_ptr<PreparedInput> input)
    {
        m_preparedInput = std::move(input);
    }

    // Called with that state once remesh() has worked it out (or, from a
    // prepared input without a fold survey, added the survey), so a host can
    // keep it for the next run.  It is valid only during the call.
    void setPreparedInputSink(std::function<void(const PreparedInput&)> sink)
    {
        m_preparedInputSink = std::move(sink);
    }

    // Whether the last remesh() started from a prepared input.
    bool usedPreparedInput() const
    {
        return m_usedPreparedInput;
    }

    // Stop after the decimation and only plan the run: the quad edge
    // length each input vertex would get and the quads of each island
    // (planVertexEdgeLengths() and the like); remesh() then makes no quads.
    void setPlanOnly(bool planOnly)
    {
        m_planOnly = planOnly;
    }

    // Plan the run as setPlanOnly() does, call `handler` on the calling
    // thread once the plan is made (before any island is parameterized),
    // and go on with the run if it returns true; false stops the run as a
    // cancellation.  The run's quads are the same with or without it.  The
    // progress of the run then reaches planReadyProgress() with the plan.
    void setPlanReadyHandler(std::function<bool()> handler)
    {
        m_planReadyHandler = std::move(handler);
    }

    // With a plan-ready handler, how far the run's progress is when it is
    // called; 0 without one.
    float planReadyProgress() const;

    // How long the last remesh() waited in its plan-ready handler.
    double planWaitSeconds() const
    {
        return 1e-6 * (double)m_planWaitUs;
    }

    // One island of the plan.  Its quads at another target N (same other
    // settings) are about max(N * areaShare, floorQuads), and its edge
    // lengths go with the inverse square root of that count.
    struct PlanIsland {
        double areaShare = 0.0;
        double plannedQuads = 0.0;
        double floorQuads = 0.0;
        // A sliver: not remeshed, so it gets no quads (see remeshIslands).
        bool leftOut = false;
    };
    static constexpr uint32_t NoPlanIsland = 0xffffffffu;

    // Per vertex given to the constructor: the planned quad edge length at
    // scaling 1 (0 where there is none), and the island it belongs to
    // (NoPlanIsland for a vertex no face uses).  A vertex the input cleanup
    // merged away takes the values of the nearest planned vertex.
    const std::vector<float>& planVertexEdgeLengths() const
    {
        return m_planVertexEdgeLengths;
    }
    const std::vector<uint32_t>& planVertexIslands() const
    {
        return m_planVertexIslands;
    }
    const std::vector<PlanIsland>& planIslands() const
    {
        return m_planIslands;
    }

    // Per island of the plan: the mesh it was planned on (its isotropic
    // remesh) and the continuous cover's map of each corner (corner c of
    // face f is 3f + c, one uv unit is one quad of the planned count).
    // Empty for a left-out island and one whose cover solve failed.
    struct PlanCover {
        std::vector<Vector3> vertices;
        std::vector<std::vector<size_t>> triangles;
        std::vector<Vector2> cornerUvs;
    };
    const std::vector<PlanCover>& planCovers() const
    {
        return m_planCovers;
    }

    // Input vertices of the sliver islands remeshIslands() left out, so the
    // lost-part measure does not count them as lost.
    const std::vector<size_t>& leftOutVertices() const
    {
        return m_leftOutVertices;
    }

    const std::vector<Vector3>& remeshedVertices()
    {
        return m_remeshedVertices;
    }

    const std::vector<std::vector<size_t>>& remeshedQuads()
    {
        return m_remeshedQuads;
    }

    const std::vector<Vector3>& decimatedVertices()
    {
        return m_decimatedVertices;
    }

    const std::vector<std::vector<size_t>>& decimatedTriangles()
    {
        return m_decimatedTriangles;
    }

    bool decimated()
    {
        return m_decimated;
    }

    const std::vector<Vector3>& isotropicVertices()
    {
        return m_isotropicVertices;
    }

    const std::vector<std::vector<size_t>>& isotropicTriangles()
    {
        return m_isotropicTriangles;
    }

    const std::vector<uint8_t>& isotropicExtractedConnectionMoved()
    {
        return m_isotropicExtractedConnectionMoved;
    }

    const std::vector<std::vector<Vector2>>& isotropicOriginalTriangleUvs()
    {
        return m_isotropicOriginalTriangleUvs;
    }

    const std::vector<std::vector<Vector2>>& isotropicTriangleUvs()
    {
        return m_isotropicTriangleUvs;
    }

    const std::vector<Vector3>& isotropicSingularVertices()
    {
        return m_isotropicSingularVertices;
    }

    const std::vector<std::pair<Vector3, Vector3>>& isotropicExtractedConnections()
    {
        return m_isotropicExtractedConnections;
    }

    bool remesh();

    // `progress` is how far island `threadIndex` has got, 0..1.  `status` names
    // the step it is on, or nullptr to keep the island's current one.  Called
    // from the island worker threads.
    void updateProgress(size_t threadIndex, float progress, const char* status = nullptr);

    // Records how long a named pipeline step took, summed over the islands that
    // ran it.  `order` places the step in the phase report; it is the step's
    // position along the pipeline, so the report reads in execution order no
    // matter which island happened to reach the step first.
    void accumulateStageTime(const char* name, float order, long long microseconds);

    // A handler for one stage of one island: maps the stage's own 0..1 fraction
    // onto [begin, end] of that island's progress, and times each named step on
    // the way through for the phase report.  `stageOrder` is where the stage sits
    // along the pipeline, so the report reads in execution order.  Only the
    // island's own worker thread calls the result.
    ProgressHandler makeStageProgress(size_t islandIndex, float begin, float end, float stageOrder);

    const std::vector<std::string>& phaseReport()
    {
        return m_phaseReport;
    }

    struct StageTime {
        std::string name;
        float order = 0.0f;
        long long microseconds = 0;
    };

    // Per-step times summed over the islands, in pipeline order; filled by a
    // completed remesh().
    const std::vector<StageTime>& stepTimes() const
    {
        return m_stageTimes;
    }

    // Per-stage measurements of the last remesh(): one "run" record, one
    // "step" record per named step, one "island" record per island, then each
    // island's solver and rounding records in island order.  Write them with
    // diagnosticsToJsonLines().
    const std::vector<DiagnosticRecord>& diagnostics() const
    {
        return m_diagnostics;
    }

    // Hands the records over and leaves diagnostics() empty.
    std::vector<DiagnosticRecord> takeDiagnostics()
    {
        std::vector<DiagnosticRecord> records;
        records.swap(m_diagnostics);
        return records;
    }

    // What cleanInput() changed in the input.
    struct InputCleanupStats {
        // Vertices merged into another across an edge no longer than the
        // tolerance.
        size_t mergedVertices = 0;
        // Triangles left with a repeated corner by the merge.
        size_t droppedTriangles = 0;
        // Connected parts left as they were because the merge would have
        // changed their topology.
        size_t keptParts = 0;
        // Triangles of zero area that remain: three distinct but collinear
        // corners, which only an edge flip can remove.
        size_t zeroAreaTriangles = 0;
        // Triangles turned to agree with their neighbours across manifold
        // edges, and pieces left as they were because no orientation fits
        // them (a Moebius strip).
        size_t flippedTriangles = 0;
        size_t nonOrientablePieces = 0;
        // Open seams joined by weldSeams() (inputsanitizer.h): boundary edge
        // pairs, vertices merged, and parts left unwelded.
        size_t weldedEdges = 0;
        size_t weldedVertices = 0;
        size_t weldKeptParts = 0;
        // Triangles of the input that use one vertex twice, removed first.
        size_t repeatedCornerTriangles = 0;
        // Triangles removed because an earlier one has the same corners.
        size_t duplicateTriangles = 0;
        // Vertices added by splitPinchedVertices(): one per extra fan.
        size_t splitVertices = 0;
    };

    // Edges up to this long are rounding noise of the float32 positions
    // hosts store: a few float32 ulps of the bounding box diagonal.
    static double inputCleanupTolerance(const std::vector<Vector3>& vertices);

    // Merges the ends of every edge no longer than `tolerance` and drops the
    // triangles that become degenerate, in each connected part whose
    // components, boundary, non-manifold edges and Euler characteristic this
    // keeps.  Coincident vertices that no edge joins stay apart (a surface
    // touching itself).  Vertices keep their indices; merged ones stay in
    // `vertices`, unused.  Without such an edge nothing is changed.
    static InputCleanupStats cleanInput(const std::vector<Vector3>& vertices,
        std::vector<std::vector<size_t>>& triangles,
        double tolerance);

    // Turns triangles so that each piece connected through manifold edges
    // (two triangles) has one orientation: the one of most of its area.
    // Island splitting follows opposite half-edges, so a flipped patch would
    // otherwise come out as an island of its own.  A consistent mesh is left
    // unchanged; counts go to `stats`.
    static void orientInput(const std::vector<Vector3>& vertices,
        std::vector<std::vector<size_t>>& triangles,
        InputCleanupStats* stats);

    static const double m_defaultSharpEdgeDegrees;

    // Per-island durations are accumulated in microseconds: a mesh split into
    // hundreds of islands spends well under a millisecond on most of them, and
    // truncating each one to whole milliseconds loses the bulk of the total.
    // Of a mesh's faces: Euler characteristic and the edges on one face or
    // on more than two.
    struct SurfaceTopology {
        size_t components = 0;
        size_t boundaryEdges = 0;
        size_t nonManifoldEdges = 0;
        long long eulerCharacteristic = 0;
    };

    // What became of an island's sharp edges between the input and T.
    struct SharpEdgeStats {
        size_t decimatedEdges = 0;
        // Edges whose ends both survived decimation but no longer share an edge.
        size_t decimationDropped = 0;
        // Detected edges left out of the remesher's chains (filterDetectedChains).
        size_t filtered = 0;
        // Edges of small crowded closed loops left out of them
        // (dropSmallClosedLoops).
        size_t smallLoops = 0;
        // Edges of T that still carry an input edge (split halves included),
        // and the edges of T's own set that pass the sharp test on T
        // (reclassifyFeatureEdges).
        size_t carried = 0;
        size_t classified = 0;
        // Edges of T's set in components shorter than three T edges, left
        // out of it (dropShortFeatureComponents).
        size_t tShort = 0;
    };

    struct DecimationStats {
        std::atomic<long long> timeUs { 0 };
        std::atomic<size_t> islandsDecimated { 0 };
        // Islands left undecimated because decimating changed their topology.
        std::atomic<size_t> islandsKeptUndecimated { 0 };
        std::atomic<size_t> islandsConsidered { 0 };
        std::atomic<size_t> trianglesBefore { 0 };
        std::atomic<size_t> trianglesAfter { 0 };
        // Conical tips the isotropic remesh kept in place (TODO 2.23).
        std::atomic<size_t> conicalTips { 0 };
    };

private:
    std::vector<Vector3> m_vertices;
    std::vector<std::vector<size_t>> m_triangles;
    std::vector<Vector3> m_remeshedVertices;
    std::vector<std::vector<size_t>> m_remeshedQuads;
    std::vector<RemeshedIsland> m_remeshedIslands;
    std::vector<size_t> m_leftOutVertices;
    std::vector<Vector3> m_decimatedVertices;
    std::vector<std::vector<size_t>> m_decimatedTriangles;
    bool m_decimated = false;
    std::vector<Vector3> m_isotropicVertices;
    std::vector<std::vector<size_t>> m_isotropicTriangles;
    std::vector<std::vector<Vector2>> m_isotropicTriangleUvs;
    std::vector<std::vector<Vector2>> m_isotropicOriginalTriangleUvs;
    std::vector<uint8_t> m_isotropicExtractedConnectionMoved;
    std::vector<Vector3> m_isotropicSingularVertices;
    std::vector<std::pair<Vector3, Vector3>> m_isotropicExtractedConnections;
    std::vector<float> m_threadProgress;
    std::vector<float> m_threadProgressWeights;
    std::vector<const char*> m_threadStatus;
    // The weighted sum of m_threadProgress, kept incrementally so that a
    // fine-grained update stays O(1) rather than a scan of every island.
    double m_progressSum = 0.0;
    int m_reportedPermille = -1;
    const char* m_reportedStatus = nullptr;
    std::vector<std::string> m_phaseReport;
    std::vector<DiagnosticRecord> m_diagnostics;
    mutable std::mutex m_progressMutex;
    std::mutex m_stageTimingMutex;
    std::vector<StageTime> m_stageTimes;
    double m_scaling = 0.0;
    size_t m_targetTriangleCount = 0;
    double m_trianglesPerQuad = QualityTrianglesPerQuad;
    double m_voxelSize = 0.0;
    // As RemeshParameters::adaptivity.
    double m_adaptivity = 0.5;
    double m_anisotropy = 1.0;
    double m_sharpEdgeDegrees = m_defaultSharpEdgeDegrees;
    // Sorted, low index first, no duplicates once remesh() has checked them.
    std::vector<std::pair<size_t, size_t>> m_markedEdges;
    size_t m_ignoredMarkedEdgeCount = 0;
    size_t m_markedEdgesDroppedIslandCount = 0;
    size_t m_markedEdgesPartlyDroppedIslandCount = 0;
    size_t m_sharpEdgesDroppedIslandCount = 0;
    size_t m_markedEdgesTooDenseIslandCount = 0;
    double m_smoothNormalDegrees = 0.0;
    bool m_useQex = true;
    bool m_keepPreviewData = true;
    bool m_repairInputFolds = false;
    bool m_flattenSpikes = false;
    bool m_tangentialQuadSmoothing = false;
    bool m_thinPartQuadSmoothing = false;
    bool m_surfaceFit = false;
    bool m_planOnly = false;
    std::function<bool()> m_planReadyHandler;
    long long m_planWaitUs = 0;
    std::shared_ptr<PreparedInput> m_preparedInput;
    std::function<void(const PreparedInput&)> m_preparedInputSink;
    bool m_usedPreparedInput = false;
    std::vector<float> m_planVertexEdgeLengths;
    std::vector<uint32_t> m_planVertexIslands;
    std::vector<PlanIsland> m_planIslands;
    std::vector<PlanCover> m_planCovers;
    ModelType m_modelType = ModelType::Organic;
    AutoRemesherProgressHandler m_progressHandler = nullptr;
    void* m_tag = nullptr;
    std::function<bool()> m_cancelCheck;
    bool m_cancelled = false;
    size_t m_islandCount = 0;
    size_t m_islandsWithoutOutput = 0;
    // Islands raised to the small-island floor, and the quads the floor adds
    // as a share of the target.
    size_t m_floorRaisedIslandCount = 0;
    double m_floorExtraQuadShare = 0.0;
    size_t m_envelopedIslandCount = 0;
    bool m_keepParts = true;
    bool m_raiseIslands = true;
    size_t m_islandRaiseTriedIslandCount = 0;
    size_t m_islandRaiseKeptIslandCount = 0;
    size_t m_islandRaiseAddedQuads = 0;
    size_t m_lostLargeIslandCount = 0;
    double m_lostLargeIslandQuads = 0.0;
    size_t m_keepPartsRetriedIslandCount = 0;
    size_t m_keepPartsKeptIslandCount = 0;

    bool remeshIslands();
    void throwIfCancelled() const;

    static double calculateAverageEdgeLength(const std::vector<Vector3>& vertices,
        const std::vector<std::vector<size_t>>& faces);
    void initializeVoxelSize();
    // `topology` is that of vertices and triangles; decimation must keep it.
    static bool decimateIfTooDense(std::vector<Vector3>& vertices,
        std::vector<std::vector<size_t>>& triangles,
        const SurfaceTopology& topology,
        double voxelSize,
        double sharpEdgeDegrees,
        FeatureEdgeSet& featureEdges,
        size_t* droppedFeatureEdges,
        size_t islandIndex,
        DecimationStats* stats);
    static void resample(std::vector<Vector3>& vertices,
        std::vector<std::vector<size_t>>& triangles,
        const SurfaceTopology& topology,
        double voxelSize,
        double adaptivity,
        double sharpEdgeDegrees,
        // In: the sharp edges of `vertices`; out: those of T.
        FeatureEdgeSet& featureEdges,
        SharpEdgeStats* sharpEdgeStats,
        double smoothNormalDegrees,
        size_t islandIndex,
        DecimationStats* decimationStats,
        std::atomic<long long>* adaptiveFieldTimeUs,
        const ProgressHandler* progressHandler,
        std::vector<Vector3>* decimatedVerticesOut,
        std::vector<std::vector<size_t>>* decimatedTrianglesOut,
        std::vector<Vector3>* conicalTipsOut);
    static double calculateMeshArea(const std::vector<Vector3>& vertices,
        const std::vector<std::vector<size_t>>& triangles);
};

}

#endif
