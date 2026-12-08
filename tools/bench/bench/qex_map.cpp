// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Quadami contributors
//
// Thin step X of the research slice (addendum 16 of docs/sessions/2026-12-02-plan-part-d-realization.md):
// the vendored extractor (libQEx, Ebke 2013) on a triangle mesh with a place in the plane per triangle corner.
//
//     qex_map IN.txt OUT.obj
//
// IN.txt: "V n", n lines "x y z"; "T m", m lines "i j k u0 v0 u1 v1 u2 v2" (indices from 0; numbers as
// printed by Python's repr, so doubles come through to the last bit). OUT.obj: the quad mesh.
// Build (no CMake target: a research tool, linked against the library an existing build made):
//     g++ -O2 -std=c++14 -DDLLEXPORT= -DOM_STATIC_BUILD -I thirdparty/libQEx/interfaces/c -I thirdparty/OpenMesh/src \
//         tools/bench/bench/qex_map.cpp <build>/libautoremesher_qex.a -o qex_map
#include <cstdio>
#include <cstdlib>
#include <vector>

#include <qex.h>

int main(int argc, char **argv)
{
    if (argc != 3) {
        std::fprintf(stderr, "usage: qex_map IN.txt OUT.obj\n");
        return 2;
    }
    FILE *in = std::fopen(argv[1], "r");
    if (!in) {
        std::perror(argv[1]);
        return 2;
    }
    unsigned int vertexCount = 0, triCount = 0;
    if (std::fscanf(in, " V %u", &vertexCount) != 1)
        return 2;
    std::vector<qex_Point3> vertices(vertexCount);
    for (auto &v : vertices)
        if (std::fscanf(in, "%lf %lf %lf", &v.x[0], &v.x[1], &v.x[2]) != 3)
            return 2;
    if (std::fscanf(in, " T %u", &triCount) != 1)
        return 2;
    std::vector<qex_Tri> tris(triCount);
    std::vector<qex_UVTri> uvs(triCount);
    for (unsigned int t = 0; t < triCount; ++t) {
        if (std::fscanf(in, "%u %u %u", &tris[t].indices[0], &tris[t].indices[1], &tris[t].indices[2]) != 3)
            return 2;
        for (int c = 0; c < 3; ++c)
            if (std::fscanf(in, "%lf %lf", &uvs[t].uvs[c].x[0], &uvs[t].uvs[c].x[1]) != 2)
                return 2;
    }
    std::fclose(in);

    qex_TriMesh mesh;
    mesh.vertex_count = vertexCount;
    mesh.tri_count = triCount;
    mesh.vertices = vertices.data();
    mesh.tris = tris.data();
    mesh.uvTris = uvs.data();
    qex_QuadMesh quads;
    quads.vertex_count = quads.quad_count = 0;
    quads.vertices = nullptr;
    quads.quads = nullptr;
    qex_extractQuadMesh(&mesh, nullptr, &quads);

    FILE *out = std::fopen(argv[2], "w");
    if (!out) {
        std::perror(argv[2]);
        return 2;
    }
    for (unsigned int v = 0; v < quads.vertex_count; ++v)
        std::fprintf(out, "v %.17g %.17g %.17g\n", quads.vertices[v].x[0], quads.vertices[v].x[1], quads.vertices[v].x[2]);
    for (unsigned int q = 0; q < quads.quad_count; ++q)
        std::fprintf(out, "f %u %u %u %u\n", quads.quads[q].indices[0] + 1, quads.quads[q].indices[1] + 1,
                     quads.quads[q].indices[2] + 1, quads.quads[q].indices[3] + 1);
    std::fclose(out);
    std::printf("quads %u vertices %u\n", quads.quad_count, quads.vertex_count);
    std::free(quads.vertices);
    std::free(quads.quads);
    return 0;
}
