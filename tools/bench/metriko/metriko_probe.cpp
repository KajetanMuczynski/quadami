// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Quadami contributors
//
// metriko-baseline probe (docs/research/tracks/metriko-baseline.md, lane P, line 5): the number of cones
// (singular vertices) of metriko's smoothest 4-direction field on one mesh. metriko starts a motorcycle only at
// a cone (tmesh/motorcycle.h), so a field with no cone gives it no T-mesh.
// Uses metriko's public field functions (github.com/komietty/metriko, MPL-2.0, commit 7932da98, a clone outside
// this repo); no metriko code is in this file. (An earlier version, 85bae08 to aef7f629, copied metriko's
// lib.h call sequence and collapse loop; it was replaced by this one.)
//
//     metriko_probe IN.obj
//
// Prints one JSON line: {"vertices": n, "cones": k}.
#include <cstdio>

#include <igl/readOBJ.h>
#include "metriko/lib.h"

int main(int argc, char **argv)
{
    if (argc != 2) {
        std::fprintf(stderr, "usage: metriko_probe IN.obj\n");
        return 2;
    }
    Eigen::MatrixXd V;
    Eigen::MatrixXi F;
    if (!igl::readOBJ(argv[1], V, F) || F.cols() != 3)
        return 2;
    metriko::Hmesh mesh(V, F);
    const auto field = metriko::FaceRosyField(mesh, 4, metriko::FieldType::Smoothest);
    const auto combed = metriko::compute_combbed_field(field, metriko::compute_seam(field));
    std::printf("{\"vertices\": %d, \"cones\": %d}\n", static_cast<int>(V.rows()),
                static_cast<int>((combed->singular.array() != 0).count()));
    return 0;
}
