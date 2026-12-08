# Changes to libQEx in this fork

Upstream: libQEx `517dcaa` (see `VENDORED.md`). The first vendoring commit is unmodified, so
`git diff <that commit> -- thirdparty/libQEx` shows exactly these changes. Why: research note
`qex-adoption-design-2026-10-21.md` (TODO 6.1b); every hang and crash below was reproduced with ab.py
replicates on #60's build and confirmed with gdb or ASan.

| # | Change | Files | Why |
|---|---|---|---|
| 1 | `Guards.hh` (new): `QEX_LOG`, `QEx::Abort`, `QEx::Limits`, `checkCirculatorsTerminate` | `src/Guards.hh`, `src/Globals.hh` | Shared by the patches below |
| 2 | Vertex-rotation and face-loop check (O(#halfedges)) after face generation, before merging, after deleting obsolete faces, before deleting merged vertices; face-loop check of each face before the n-gon merge rebuilds it; throws `QEx::Abort` | `Guards.hh`, `MeshExtractorT.cc`, `QuadExtractorPostprocT.cc`, `qex.cc` | On folded maps QEx's own `add_face` (and later OpenMesh's `delete_face` at pinched vertices) leaves a vertex whose rotation never returns to its start; `PolyConnectivity::valence` and `delete_vertex` then loop forever (sword corpus runs). `delete_face` can also cut another face's loop open in the middle of the merge pass; the next face circulation then grew a vector until memory ran out (`sculpt_parts` Quality 15000, 4–12 GB) |
| 9 | `add_face` throws when a local edge, or its opposite, is not connected to a grid vertex | `MeshExtractorT.cc` | The opposite of a traced local edge can be connected one way only on folded maps; `add_face` indexed the grid vertices with its signal value (heap overflow, segfault: `sculpt_parts` Quality 5000) |
| 10 | `add_face` throws when the opposite of the previous connected local edge around a vertex has no halfedge yet | `MeshExtractorT.cc` | It set `next` through halfedge index −1 (heap overflow, `free(): invalid size`, rc 134: a test-only scan model at Quality 10000 in 1 of 6 replicates; ASan pointed at the write) |
| 11 | `add_face` relinks each vertex's outgoing halfedge with `adjustOutgoingHalfedgeBounded` (`Guards.hh`) instead of OpenMesh's `adjust_outgoing_halfedge`; it throws when the vertex rotation does not return to its start | `Guards.hh`, `MeshExtractorT.cc` | On a folded map a rotation can run into a cycle that misses its start; OpenMesh's circulator then never ended, before patch 2's check after face generation could see it (`ext_mosquito` at 2000 quads: 29 min at 100 % CPU in `adjust_outgoing_halfedge`). Same visiting order, so the result is unchanged wherever the circulator ended |
| 12 | `create_faces` (n-gon merge) walks vertex rotations with `outgoingHalfedgesBounded` (`Guards.hh`), which throws when a rotation does not close; its assert-only "redundant boundary check" loop is compiled in debug builds only | `Guards.hh`, `QuadExtractorPostprocT.cc` | A rotation broken while the merged faces are added made the circulator spin forever (`ext_watch` island at 1462 quads); a vertex-rotation check before `create_faces` does not see it. Same visiting order |
| 13 | `checkOutgoingHalfedgesLive` (`Guards.hh`) before the n-gon merge's own `garbage_collection` (`ngons_to_quads`): a vertex that is not deleted must not keep a deleted outgoing halfedge; and `checkHandlesInRange` before the last `garbage_collection` in `mergePolyToQuad`: every vertex and halfedge handle must be invalid or inside the arrays. Either throws `QEx::Abort` | `Guards.hh`, `QuadExtractorPostprocT.cc`, `qex.cc` | Cause, traced on `ext_watch` (u3) at 2000 quads: libQEx's extraction can build a face with a self-loop edge (both ends at one vertex) on a folded map. OpenMesh's `delete_face` assumes manifold connectivity and left that vertex on one of the deleted halfedges (both stray vertices of the failing island sat on such an edge; in other islands of the same run it also happened at pinched vertices, and the merge later deleted those vertices). The merge's `garbage_collection` moved the deleted halfedge past the array and remapped the vertex there, and the next collection read its map out of bounds (ASan heap-buffer-overflow, the same on 4 threads and on 1 CPU; a segfault in some plain runs, garbage connectivity in the rest). Not a data race. The first check stops it where it starts; the range check stays because the last collection reads out of bounds on any stray handle. Removing self-loop edges at extraction would keep such islands on libQEx, but changes output wherever the merge repairs them today, so it is not done here |
| 3 | Step budget: one counter per extraction, charged in `find_path` and in `try_connect_incomplete_gvertices`; over `Limits::max_steps` throws | `MeshExtractorT.hh/.cc` | `try_connect_incomplete_gvertices` loops forever on inconsistent connections (thin ellipsoid); `find_path` walks up to 10⁵ steps per path on degenerate triangles (thin torus: 26–235 s per run) |
| 4 | Grid-vertex cap: over `Limits::max_grid_vertices` throws | `MeshExtractorT.hh/.cc` | Bounds memory by the target quad count rather than by how much the map folds |
| 5 | `getNextConnectedLeiWithHE` returns null after a full turn without a candidate | `MeshExtractorT.cc` | It returned its start edge, whose halfedge index is −1; `add_face` wrote through it (heap overflow; crash and 8.3 GB runs on a real sculpt) |
| 6 | No face of more than 4 grid vertices that all lie on the input boundary | `MeshExtractorT.cc` | QEx closes each open boundary with one n-gon |
| 7 | `std::cout`/`std::cerr` → `QEX_LOG` (compiled out) | all sources | Millions of diagnostic lines on folded maps: minutes of I/O, logs filling the disk |
| 8 | `extractQuadMeshOMLimited` (C++ linkage) | `interfaces/c/qex.h/.cc` | Entry point with the limits; returns the steps used |
| 14 | Transition functions: the rotation from `atan2` of `a·conj(b)` and an exact quarter-turn rotation (`quarterTurns`, `rotateQuarterTurns`) instead of `std::log` of a complex quotient and `std::pow(i, r)`; `acos`, `log` and `pow` from `thirdparty/samemath` | `TransitionFunction.hh`, `MeshExtractorT.cc` | The same bits on every platform (docs/TODO.md 2.9b): complex division, `log` and `pow` differ in the last bits between libstdc++, libc++ and the MSVC library and between libms. The rotation is the same integer wherever the quotient's argument is not within rounding of an odd multiple of 45° |

## Reproducing patch 10 (no fixture in the repo)

The only input known to reach patch 10's site is a test-only scan: the Stanford Happy Buddha, under research-use
terms, so neither it nor anything derived from it may be committed. Searches that found no other trigger:
- the corpus, closed, sculpt and brush sets (1,296 replicate-runs);
- 20 public external models (240 runs);
- 300,000 small folded flat maps;
- 6,000 bumpy, twisted and folded spheres through the whole pipeline.

Crops of the failing island's map (179 to 47,745 triangles) don't reach it either, because the state depends on the
order in which the whole island is traced. To rerun it on a private copy (`tools/bench/fetch_external.py` with
the test-only manifest):

    cmake -S . -B build/asan -DCMAKE_BUILD_TYPE=RelWithDebInfo \
        "-DCMAKE_CXX_FLAGS=-fsanitize=address -fno-omit-frame-pointer" "-DCMAKE_EXE_LINKER_FLAGS=-fsanitize=address"
    cmake --build build/asan --target autoremesher-cli
    # 1-ulp replicate 1 of the scan, as ab.py makes it (tools/bench/ab.py perturbed(src, 1, work))
    ASAN_OPTIONS=detect_leaks=0 build/asan/autoremesher-cli -i <work>/inputs/<hash>-u1.obj -o out.obj \
        --target-quads 10000 --resolution quality

Without the patch, ASan reports a heap-buffer-overflow WRITE in `OpenMesh::ArrayKernel::set_next_halfedge_handle`
from `add_face` (and a plain build aborts with `free(): invalid size`). With it, the island falls back with
"previous edge around a vertex has no halfedge". `ab.py run <ref> --set external_testonly --only ext_happy
--replicates 5` with `AR_CORPUS` set to the test-only corpus covers it.
