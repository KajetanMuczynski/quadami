// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Quadami contributors
//
// Driver for the metriko-baseline probe (docs/research/tracks/metriko-baseline.md, lane P): runs
// metriko::compute_quadrangulation (github.com/komietty/metriko, MPL-2.0, commit 7932da98, built from a
// clone outside this repo; none of its code is in this file) on one triangle mesh.
//
//     metriko_run IN.obj SCALE OUT.obj [--no-refine]
//
// SCALE is metriko's quad edge length as a fraction of the input's bounding-box diagonal. Prints one JSON
// line: {"ok": true, "quads": n, "seconds": t} or {"ok": false, "error": "...", "seconds": t}. Exit status
// 0 when ok, 1 when compute_quadrangulation returned an error (it catches every exception and returns
// its what() text).
// --no-refine: compute_quadrangulation_impl(V, F, SCALE, false, false), metriko's last step (the quad relaxation
// on the surface) switched off; exceptions caught here as compute_quadrangulation catches them (line 6).
// Build: see CMakeLists.txt in this folder (-DMETRIKO_DIR=<clone>), Clang 19 with libc++ (C++23).
#include <chrono>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <string>

#include <igl/readOBJ.h>
#include "metriko/lib.h"

static std::string json_escape(const std::string &s)
{
    std::string r;
    for (char c : s) {
        if (c == '"' || c == '\\') {
            r += '\\';
            r += c;
        } else if (static_cast<unsigned char>(c) < 0x20) {
            char buf[8];
            std::snprintf(buf, sizeof buf, "\\u%04x", c);
            r += buf;
        } else {
            r += c;
        }
    }
    return r;
}

int main(int argc, char **argv)
{
    const bool norefine = argc == 5 && std::string(argv[4]) == "--no-refine";
    if (argc != 4 && !norefine) {
        std::fprintf(stderr, "usage: metriko_run IN.obj SCALE OUT.obj [--no-refine]\n");
        return 2;
    }
    Eigen::MatrixXd V;
    Eigen::MatrixXi F;
    if (!igl::readOBJ(argv[1], V, F) || F.cols() != 3) {
        std::fprintf(stderr, "cannot read a triangle mesh from %s\n", argv[1]);
        return 2;
    }
    const auto t0 = std::chrono::steady_clock::now();
    std::expected<metriko::RemeshResult, std::string> res;
    if (norefine) {
        try {
            auto q = metriko::compute_quadrangulation_impl(V, F, std::stod(argv[2]), false, false);
            res = metriko::RemeshResult{std::move(q.q_pos), std::move(q.q_idx), std::move(q.q_val)};
        } catch (const std::exception &ex) {
            res = std::unexpected(std::string(ex.what()));
        } catch (...) {
            res = std::unexpected(std::string("unknown error"));
        }
    } else {
        res = metriko::compute_quadrangulation(V, F, std::stod(argv[2]));
    }
    const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    if (!res) {
        std::printf("{\"ok\": false, \"error\": \"%s\", \"seconds\": %.3f}\n", json_escape(res.error()).c_str(), sec);
        return 1;
    }
    std::ofstream o(argv[3]);
    o.precision(17);
    for (int v = 0; v < res->pos.rows(); ++v)
        o << "v " << res->pos(v, 0) << ' ' << res->pos(v, 1) << ' ' << res->pos(v, 2) << '\n';
    for (int q = 0; q < res->idx.rows(); ++q) {
        o << 'f';
        for (int j = 0; j < res->idx.cols(); ++j)
            o << ' ' << res->idx(q, j) + 1;
        o << '\n';
    }
    std::printf("{\"ok\": true, \"quads\": %d, \"seconds\": %.3f}\n", static_cast<int>(res->idx.rows()), sec);
    return 0;
}
