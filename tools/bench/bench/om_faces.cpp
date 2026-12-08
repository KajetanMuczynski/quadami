// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Quadami contributors
//
// Research (track numbers-are-a-mesh, point 2): what OpenMesh's half-edge mesh holds of an OBJ quad complex.
// Adds each face with PolyConnectivity::add_face (as libQEx builds its output) and counts the refused ones.
//
//     om_faces A.obj [B.obj ...]       -> per file: faces in file, faces added, V E F of the mesh, boundary edges
// Build (against the library any CMake build of this repo made):
//     g++ -O2 -std=c++14 -DOM_STATIC_BUILD -I thirdparty/OpenMesh/src tools/bench/bench/om_faces.cpp \
//         <build>/libautoremesher_qex.a -o om_faces
#include <OpenMesh/Core/Mesh/PolyMesh_ArrayKernelT.hh>
#include <cstdio>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

typedef OpenMesh::PolyMesh_ArrayKernelT<> Mesh;

int main(int argc, char **argv)
{
    for (int a = 1; a < argc; ++a) {
        std::ifstream in(argv[a]);
        std::string line;
        Mesh mesh;
        std::vector<Mesh::VertexHandle> vs;
        size_t inFile = 0, added = 0;
        while (std::getline(in, line)) {
            std::istringstream s(line);
            std::string tag;
            s >> tag;
            if (tag == "v") {
                double x, y, z;
                s >> x >> y >> z;
                vs.push_back(mesh.add_vertex(Mesh::Point(x, y, z)));
            } else if (tag == "f") {
                std::vector<Mesh::VertexHandle> f;
                int i;
                while (s >> i)
                    f.push_back(vs[i - 1]);
                ++inFile;
                if (mesh.add_face(f).is_valid())
                    ++added;
            }
        }
        size_t border = 0;
        for (auto e : mesh.edges())
            border += mesh.is_boundary(e);
        std::printf("%s | faces in file %zu | added %zu | V %zu E %zu F %zu | boundary edges %zu\n", argv[a], inFile, added,
            mesh.n_vertices(), mesh.n_edges(), mesh.n_faces(), border);
    }
    return 0;
}
