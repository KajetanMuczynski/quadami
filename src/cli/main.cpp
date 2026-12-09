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
// autoremesher-cli: the remeshing core behind a command line, without Qt.
// The Blender add-on runs it as its worker process (addon/README.md).
#include "build_id.h"
#include "objfile.h"
#include "stdincontrol.h"
#include <AutoRemesher/Remesh>
#include <array>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <locale>
#include <sstream>
#include <string>
#include <vector>
#ifdef _WIN32
#include <windows.h>
#endif

#ifndef AUTOREMESHER_VERSION
#define AUTOREMESHER_VERSION "unknown"
#endif

namespace {

using namespace AutoRemesher;

const char* const usage = "Usage: autoremesher-cli -i input.obj -o output.obj [options]\n"
                          "\n"
                          "Quad-remeshes a triangle or polygon mesh (Wavefront OBJ).\n"
                          "\n"
                          "Options:\n"
                          "  -i, --input <file.obj>      mesh to remesh (required unless --input-cache\n"
                          "                              names a usable file); its line elements\n"
                          "                              (l a b ...) are marked edges, kept as creases\n"
                          "  -o, --output <file.obj>     where to write the quad mesh (required)\n"
                          "  --report-json <file.json>   status and quality report, also written when\n"
                          "                              the run fails (schema autoremesher.remesh-result)\n"
                          "  --stage-diagnostics <file>  per-stage solver, rounding and timing records as\n"
                          "                              JSON lines (schema autoremesher.stage-diagnostics)\n"
                          "  --target-quads <count>      target quad count (default 50000, at most\n"
                          "                              2000000; about 22 KB of memory per quad)\n"
                          "  --adaptivity <0..1>         curvature-adaptive density (default 0.5)\n"
                          "  --anisotropy <0..1>         curvature-adaptive elongation (default 1)\n"
                          "  --edge-scaling <factor>     quad edge length factor (default 1)\n"
                          "  --sharp-edge <degrees>      dihedral angle of sharp edges (default 90)\n"
                          "  --smooth-normal <degrees>   > 0 projects onto a smoothed input (default 0)\n"
                          "  --resolution fast|quality   triangle mesh the quads are solved on: quality\n"
                          "                              gives cleaner quads, fast takes about 2/3 of\n"
                          "                              the time; same quad count (default quality)\n"
                          "  --extractor qex|trace       qex: libQEx, falling back to our own tracing per\n"
                          "                              island; trace: only our own (default qex)\n"
                          "  --fold-repair on|off        untangle folded-over input triangles (brush\n"
                          "                              leftovers) before remeshing (default off)\n"
                          "  --flatten-spikes on|off     with --fold-repair on: where a fold cannot be\n"
                          "                              untangled, also lower needle spikes near it\n"
                          "                              (changes the shape; default off)\n"
                          "  --keep-parts on|off         run a part of the model again when its result\n"
                          "                              lost a piece a quad or more in area (an ear, an\n"
                          "                              eye socket), with the cones near the piece\n"
                          "                              kept, and keep the better result (default on)\n"
                          "  --raise-islands on|off      run a separate part of at most a quarter of the\n"
                          "                              area again at more quads when it lost a piece\n"
                          "                              (a leaf, a leg), up to 8 times its quads and a\n"
                          "                              quarter of the target in all (default on)\n"
                          "  --quad-smoothing laplacian|tangential|thin-part\n"
                          "                              how the extracted quads are smoothed: tangential\n"
                          "                              slides them along the surface and keeps ridges\n"
                          "                              and creases; thin-part does so only where the\n"
                          "                              surface is thinner than about a quad (default)\n"
                          "  --surface-fit on|off        move the vertices along their normals so the\n"
                          "                              quads fit the input instead of passing through\n"
                          "                              it (nearer the input over curves and creases;\n"
                          "                              vertices end up to half a quad edge off the\n"
                          "                              input; same faces; default off)\n"
                          "  --plan-output <file>        also plan the run as --plan-only does, once\n"
                          "                              every part is decimated, and write the plan\n"
                          "                              there (same format) before going on; the\n"
                          "                              mesh is the same as without it\n"
                          "  --plan-report-json <file>   with --plan-output: the plan's report (as\n"
                          "                              --report-json of --plan-only)\n"
                          "  --wait-after-plan           with --plan-output and --stdin-control: after\n"
                          "                              the plan, print 'Waiting for \"continue\"' and\n"
                          "                              go on only when stdin receives that line\n"
                          "                              (\"cancel\" or a closed stdin cancels)\n"
                          "  --plan-only                 only plan the run (the run up to the continuous\n"
                          "                              cover solve, about half its time; no rounding,\n"
                          "                              no quads): --output then gets, per\n"
                          "                              input vertex, the planned quad edge length as\n"
                          "                              float32 and then its island as uint32, both\n"
                          "                              little-endian; the islands are in the report\n"
                          "  --plan-cover-output <file>  with --plan-only or --plan-output: the mesh\n"
                          "                              the plan was made on, as float32 xyz per\n"
                          "                              vertex, uint32 corners per triangle, float32\n"
                          "                              uv per corner (one unit is one quad) and the\n"
                          "                              uint32 island of each triangle, little-endian;\n"
                          "                              the counts are in the report's plan\n"
                          "  --lost-parts-reference <count>\n"
                          "                              also count lost parts in the report at the quad\n"
                          "                              width of this target (an earlier run's), so its\n"
                          "                              losses can be tracked (default 0: off)\n"
                          "  --symmetry <planes>         mirror symmetry: x, y, z or a comma list (x,y);\n"
                          "                              a minus keeps the negative side (-x). The\n"
                          "                              kept part is remeshed at the target halved per\n"
                          "                              plane and mirrored back, welded on the planes\n"
                          "                              (default: none)\n"
                          "  --symmetry-center <x,y,z>   where the planes cross the axes (default 0,0,0)\n"
                          "  --input-cache <file>        keep the prepared input (cleanup, fold check,\n"
                          "                              island split) in this file: read when it holds\n"
                          "                              the same mesh and fold settings from this build,\n"
                          "                              else written; same output either way.  Without\n"
                          "                              --input the mesh comes from the file, and a file\n"
                          "                              that cannot give it fails with \"input cache\n"
                          "                              unusable\" in the report\n"
                          "  --guide-edges <file>        the edges of the user's guides as line elements\n"
                          "                              (l a b ..., indices into the input's vertices):\n"
                          "                              the report then says per guide whether an edge\n"
                          "                              loop runs along it unbroken and where it stops.\n"
                          "                              Only measured: to follow a guide, also mark its\n"
                          "                              edges in the input\n"
                          "  --stdin-control             cancel when stdin receives the line \"cancel\"\n"
                          "                              or is closed; the report then says \"cancelled\"\n"
                          "  -h, --help                  show this text\n"
                          "  -v, --version               show the version\n"
                          "\n"
                          "Progress goes to stdout as \"<percent>% done. <step>\" lines.\n"
                          "Exit status: 0 remeshed, 1 bad arguments or files, 2 the remesh did not\n"
                          "succeed (rejected input, cancelled or no faces; see the report).\n";

// "x", "-x,y": RemeshParameters::symmetryAxes and symmetryKeepNegative.
bool parseSymmetry(const std::string& text, RemeshParameters* parameters)
{
    uint32_t axes = 0, negative = 0;
    std::string item;
    std::istringstream stream(text);
    while (std::getline(stream, item, ',')) {
        bool minus = false;
        if (!item.empty() && ('-' == item[0] || '+' == item[0])) {
            minus = '-' == item[0];
            item.erase(0, 1);
        }
        if (1 != item.size())
            return false;
        const char c = (char)std::tolower((unsigned char)item[0]);
        if (c < 'x' || c > 'z')
            return false;
        const uint32_t bit = 1u << (c - 'x');
        if (axes & bit)
            return false;
        axes |= bit;
        if (minus)
            negative |= bit;
    }
    if (0 == axes)
        return false;
    parameters->symmetryAxes = axes;
    parameters->symmetryKeepNegative = negative;
    return true;
}

bool parseCenter(const std::string& text, std::array<double, 3>* center)
{
    std::istringstream stream(text);
    stream.imbue(std::locale::classic());
    std::string item;
    for (int axis = 0; axis < 3; ++axis) {
        if (!std::getline(stream, item, ','))
            return false;
        std::istringstream number(item);
        number.imbue(std::locale::classic());
        double value = 0.0;
        if (!(number >> value) || !std::isfinite(value))
            return false;
        (*center)[axis] = value;
    }
    return !std::getline(stream, item, ',');
}

struct Options {
    std::string inputPath;
    std::string inputCachePath;
    std::string guideEdgesPath;
    std::string outputPath;
    std::string reportJsonPath;
    std::string stageDiagnosticsPath;
    RemeshParameters parameters;
    bool stdinControl = false;
    bool planOnly = false;
    std::string planOutputPath;
    std::string planReportJsonPath;
    std::string planCoverOutputPath;
    bool waitAfterPlan = false;
};

// Above this many quads the run needs gigabytes, so the command line says
// how many (the Blender add-on asks first at the same count).
const uint32_t largeTargetQuadCount = 200000;

// Lives until exit, so the detached stdin reader never outlives it.
CancelToken g_stdinCancelToken;
Cli::ContinueGate g_continueGate;

bool parseDouble(const std::string& text, double* value)
{
    if (text.empty())
        return false;
    char* end = nullptr;
    *value = std::strtod(text.c_str(), &end);
    return '\0' == *end;
}

bool parseCount(const std::string& text, uint32_t* value)
{
    if (text.empty() || '-' == text[0])
        return false;
    char* end = nullptr;
    const unsigned long long parsed = std::strtoull(text.c_str(), &end, 10);
    if ('\0' != *end || parsed > 0xffffffffull)
        return false;
    *value = (uint32_t)parsed;
    return true;
}

// The plan file of --plan-only and --plan-output: per input vertex the
// planned quad edge as float32, then its island as uint32, little-endian.
bool writePlan(const std::string& path, const RemeshPlan& plan, std::string* error)
{
    std::string bytes(plan.vertexEdgeLengths.size() * 4 + plan.vertexIslands.size() * 4, '\0');
    if (!plan.vertexEdgeLengths.empty())
        std::memcpy(&bytes[0], plan.vertexEdgeLengths.data(), plan.vertexEdgeLengths.size() * 4);
    if (!plan.vertexIslands.empty())
        std::memcpy(&bytes[plan.vertexEdgeLengths.size() * 4], plan.vertexIslands.data(), plan.vertexIslands.size() * 4);
    return Cli::writeTextFile(path, bytes, error);
}

// The file of --plan-cover-output: positions, triangles, corner uvs and the
// triangles' islands, one array after the other, little-endian.
bool writePlanCover(const std::string& path, const PlanCover& cover, std::string* error)
{
    std::string bytes;
    const auto append = [&bytes](const void* data, size_t size) {
        if (size > 0)
            bytes.append(static_cast<const char*>(data), size);
    };
    append(cover.positions.data(), cover.positions.size() * 4);
    append(cover.triangles.data(), cover.triangles.size() * 4);
    append(cover.cornerUvs.data(), cover.cornerUvs.size() * 4);
    append(cover.triangleIslands.data(), cover.triangleIslands.size() * 4);
    return Cli::writeTextFile(path, bytes, error);
}

// Returns 0 to run, otherwise the exit status (after --help or an error).
int parseArguments(const std::vector<std::string>& arguments, Options* options)
{
    for (size_t i = 1; i < arguments.size(); ++i) {
        std::string name = arguments[i];
        std::string value;
        bool hasValue = false;
        const size_t equals = name.find('=');
        if (0 == name.compare(0, 2, "--") && std::string::npos != equals) {
            value = name.substr(equals + 1);
            name.erase(equals);
            hasValue = true;
        }
        if ("-h" == name || "--help" == name) {
            std::fputs(usage, stdout);
            return -1;
        }
        if ("-v" == name || "--version" == name) {
            std::printf("autoremesher-cli %s (build %s, remesh interface %d.%d)\n", AUTOREMESHER_VERSION,
                AUTOREMESHER_BUILD_ID, InterfaceVersionMajor, InterfaceVersionMinor);
            return -1;
        }
        if ("--stdin-control" == name) {
            options->stdinControl = true;
            continue;
        }
        if ("--plan-only" == name) {
            options->planOnly = true;
            continue;
        }
        if ("--wait-after-plan" == name) {
            options->waitAfterPlan = true;
            continue;
        }
        if (!hasValue) {
            if (i + 1 >= arguments.size()) {
                std::fprintf(stderr, "Error: %s needs a value\n", name.c_str());
                return 1;
            }
            value = arguments[++i];
        }
        bool valid = true;
        RemeshParameters& parameters = options->parameters;
        if ("-i" == name || "--input" == name)
            options->inputPath = value;
        else if ("--input-cache" == name)
            options->inputCachePath = value;
        else if ("--guide-edges" == name)
            options->guideEdgesPath = value;
        else if ("-o" == name || "--output" == name)
            options->outputPath = value;
        else if ("--report-json" == name)
            options->reportJsonPath = value;
        else if ("--stage-diagnostics" == name)
            options->stageDiagnosticsPath = value;
        else if ("--plan-output" == name)
            options->planOutputPath = value;
        else if ("--plan-report-json" == name)
            options->planReportJsonPath = value;
        else if ("--plan-cover-output" == name)
            options->planCoverOutputPath = value;
        else if ("--target-quads" == name)
            valid = parseCount(value, &parameters.targetQuadCount);
        else if ("--adaptivity" == name)
            valid = parseDouble(value, &parameters.adaptivity);
        else if ("--anisotropy" == name)
            valid = parseDouble(value, &parameters.anisotropy);
        else if ("--edge-scaling" == name)
            valid = parseDouble(value, &parameters.edgeScaling);
        else if ("--sharp-edge" == name)
            valid = parseDouble(value, &parameters.sharpEdgeDegrees);
        else if ("--smooth-normal" == name)
            valid = parseDouble(value, &parameters.smoothNormalDegrees);
        else if ("--lost-parts-reference" == name)
            valid = parseCount(value, &parameters.lostPartsReferenceTarget);
        else if ("--symmetry" == name) {
            if (!parseSymmetry(value, &parameters)) {
                std::fprintf(stderr, "Error: --symmetry must be x, y, z or a comma list of them, each "
                                     "with an optional minus, not %s\n",
                    value.c_str());
                return 1;
            }
        } else if ("--symmetry-center" == name)
            valid = parseCenter(value, &parameters.symmetryCenter);
        else if ("--extractor" == name) {
            if (!parseExtractor(value, &parameters.extractor)) {
                std::fprintf(stderr, "Error: --extractor must be qex or trace, not %s\n", value.c_str());
                return 1;
            }
        } else if ("--quad-smoothing" == name) {
            if (!parseQuadSmoothing(value, &parameters.quadSmoothing)) {
                std::fprintf(stderr, "Error: --quad-smoothing must be laplacian, tangential or thin-part, not %s\n", value.c_str());
                return 1;
            }
        } else if ("--resolution" == name) {
            if (!parseMeshResolution(value, &parameters.resolution)) {
                std::fprintf(stderr, "Error: --resolution must be fast or quality, not %s\n", value.c_str());
                return 1;
            }
        } else if ("--fold-repair" == name) {
            if ("on" != value && "off" != value) {
                std::fprintf(stderr, "Error: --fold-repair must be on or off, not %s\n", value.c_str());
                return 1;
            }
            parameters.repairFolds = "on" == value;
        } else if ("--keep-parts" == name) {
            if ("on" != value && "off" != value) {
                std::fprintf(stderr, "Error: --keep-parts must be on or off, not %s\n", value.c_str());
                return 1;
            }
            parameters.keepParts = "on" == value;
        } else if ("--raise-islands" == name) {
            if ("on" != value && "off" != value) {
                std::fprintf(stderr, "Error: --raise-islands must be on or off, not %s\n", value.c_str());
                return 1;
            }
            parameters.raiseIslands = "on" == value;
        } else if ("--surface-fit" == name) {
            if ("on" != value && "off" != value) {
                std::fprintf(stderr, "Error: --surface-fit must be on or off, not %s\n", value.c_str());
                return 1;
            }
            parameters.surfaceFit = "on" == value;
        } else if ("--flatten-spikes" == name) {
            if ("on" != value && "off" != value) {
                std::fprintf(stderr, "Error: --flatten-spikes must be on or off, not %s\n", value.c_str());
                return 1;
            }
            parameters.flattenSpikes = "on" == value;
        } else {
            std::fprintf(stderr, "Error: unknown option %s (see --help)\n", name.c_str());
            return 1;
        }
        if (!valid) {
            std::fprintf(stderr, "Error: %s: not a valid number: %s\n", name.c_str(), value.c_str());
            return 1;
        }
    }
    if ((options->inputPath.empty() && options->inputCachePath.empty()) || options->outputPath.empty()) {
        std::fprintf(stderr, "Error: --input (or --input-cache) and --output are required (see --help)\n");
        return 1;
    }
    if (!options->planOutputPath.empty() && options->planOnly) {
        std::fprintf(stderr, "Error: --plan-output is for a run; --plan-only writes its plan to --output\n");
        return 1;
    }
    if (!options->planCoverOutputPath.empty() && !options->planOnly && options->planOutputPath.empty()) {
        std::fprintf(stderr, "Error: --plan-cover-output needs --plan-only or --plan-output\n");
        return 1;
    }
    if ((!options->planReportJsonPath.empty() || options->waitAfterPlan) && options->planOutputPath.empty()) {
        std::fprintf(stderr, "Error: --plan-report-json and --wait-after-plan need --plan-output\n");
        return 1;
    }
    if (!options->planOutputPath.empty() && 0 != options->parameters.symmetryAxes) {
        std::fprintf(stderr, "Error: --plan-output plans the whole mesh; a --symmetry run remeshes a cut part\n");
        return 1;
    }
    if (options->waitAfterPlan && !options->stdinControl) {
        std::fprintf(stderr, "Error: --wait-after-plan needs --stdin-control (it waits for \"continue\")\n");
        return 1;
    }
    if (options->parameters.flattenSpikes && !options->parameters.repairFolds) {
        std::fprintf(stderr, "Error: --flatten-spikes on needs --fold-repair on\n");
        return 1;
    }
    // Above the core's maximum the remesh itself refuses with a message.
    const uint32_t targetQuads = options->parameters.targetQuadCount;
    if (targetQuads > largeTargetQuadCount && targetQuads <= MaximumTargetQuadCount) {
        std::fprintf(stderr, "Warning: --target-quads %u needs about %.1f GB of memory\n",
            targetQuads, targetQuads * ApproximatePeakBytesPerQuad / 1e9);
    }
    return 0;
}

// Several steps are shorter than one percent of the run, so a new step is
// printed even when the percentage has not changed.
void printProgress(float fraction, const char* step)
{
    static int lastPercent = -1;
    static std::string lastStep;
    const int percent = (int)(fraction * 100);
    if (percent == lastPercent && lastStep == step)
        return;
    lastPercent = percent;
    lastStep = step;
    if ('\0' == step[0])
        std::printf("%d%% done.\n", percent);
    else
        std::printf("%d%% done. %s\n", percent, step);
    std::fflush(stdout);
}

int run(const std::vector<std::string>& arguments)
{
    Options options;
    const int parsed = parseArguments(arguments, &options);
    if (0 != parsed)
        return parsed < 0 ? 0 : parsed;

    if (options.stdinControl)
        Cli::startStdinControlReader(&g_stdinCancelToken, &g_continueGate);

    RemeshResult result;
    RemeshRequest request;
    request.parameters = options.parameters;
    request.inputCachePath = options.inputCachePath;
    request.inputCacheTag = AUTOREMESHER_BUILD_ID;
    std::string error;
    // Without --input the mesh comes from the input cache.
    if ((options.inputPath.empty()
            || Cli::readObj(options.inputPath, &request.positions, &request.triangles, &request.featureEdges, &error))
        && (options.guideEdgesPath.empty() || Cli::readLines(options.guideEdgesPath, &request.guideEdges, &error))) {
        RemeshCallbacks callbacks;
        callbacks.progress = printProgress;
        if (options.stdinControl)
            callbacks.cancel = &g_stdinCancelToken;
        if (!options.planOutputPath.empty()) {
            // Written while the run waits (the plan file last: a host that
            // sees the line below finds both complete).
            callbacks.planReady = [&options](const RemeshResult& plan) {
                std::string planError;
                if (!options.planReportJsonPath.empty()
                    && !Cli::writeTextFile(options.planReportJsonPath, toJson(plan), &planError)) {
                    std::fprintf(stderr, "Error: %s\n", planError.c_str());
                    return false;
                }
                if (!options.planCoverOutputPath.empty()
                    && !writePlanCover(options.planCoverOutputPath, plan.plan.cover, &planError)) {
                    std::fprintf(stderr, "Error: %s\n", planError.c_str());
                    return false;
                }
                if (!writePlan(options.planOutputPath, plan.plan, &planError)) {
                    std::fprintf(stderr, "Error: %s\n", planError.c_str());
                    return false;
                }
                std::printf("Planned: about %.0f quads on %zu islands in %.2f s\n",
                    plan.plan.plannedQuads, plan.plan.islands.size(), plan.report.seconds);
                if (!options.waitAfterPlan) {
                    std::fflush(stdout);
                    return true;
                }
                std::printf("Waiting for \"continue\"\n");
                std::fflush(stdout);
                return g_continueGate.wait();
            };
        }
        result = options.planOnly ? planRemesh(request, callbacks) : remesh(request, callbacks);
    } else {
        result.status = RemeshStatus::InvalidInput;
        result.message = error;
        result.parameters = options.parameters;
    }

    if (RemeshStatus::Ok == result.status && options.planOnly) {
        if ((!options.planCoverOutputPath.empty() && !writePlanCover(options.planCoverOutputPath, result.plan.cover, &error))
            || !writePlan(options.outputPath, result.plan, &error)) {
            result.status = RemeshStatus::Failed;
            result.message = error;
        }
    } else if (RemeshStatus::Ok == result.status && !Cli::writeObj(options.outputPath, result.mesh, &error)) {
        result.status = RemeshStatus::Failed;
        result.message = error;
    }
    bool reportWritten = true;
    if (!options.reportJsonPath.empty())
        reportWritten = Cli::writeTextFile(options.reportJsonPath, toJson(result), &error);
    if (reportWritten && !options.stageDiagnosticsPath.empty()) {
        const std::vector<std::pair<std::string, std::string>> context = {
            { "input", options.inputPath },
            { "target_quads", std::to_string(options.parameters.targetQuadCount) },
        };
        reportWritten = Cli::writeTextFile(options.stageDiagnosticsPath,
            diagnosticsToJsonLines(result.stageDiagnostics, context), &error);
    }

    if (RemeshStatus::Ok == result.status && options.planOnly) {
        std::printf("Planned: about %.0f quads on %zu islands in %.2f s\n",
            result.plan.plannedQuads, result.plan.islands.size(), result.report.seconds);
    } else if (RemeshStatus::Ok == result.status) {
        const QualityReport& report = result.report;
        std::printf("Remeshed: %zu quads, %zu other faces, %zu vertices in %.2f s\n",
            report.quadCount, report.nonQuadCount, report.vertexCount, report.seconds);
    } else {
        std::fprintf(stderr, "Error: %s: %s\n", toString(result.status), result.message.c_str());
    }
    if (!reportWritten) {
        std::fprintf(stderr, "Error: %s\n", error.c_str());
        return 1;
    }
    return RemeshStatus::Ok == result.status ? 0 : 2;
}

}

#ifdef _WIN32
// The wide entry point gets the arguments in UTF-16, so paths with characters
// outside the ANSI code page (a user name like "Łucja") survive.
int wmain(int argc, wchar_t** argv)
{
    std::vector<std::string> arguments;
    for (int i = 0; i < argc; ++i) {
        const int size = WideCharToMultiByte(CP_UTF8, 0, argv[i], -1, nullptr, 0, nullptr, nullptr);
        std::string argument(size > 0 ? (size_t)size : 1, '\0');
        if (size > 0)
            WideCharToMultiByte(CP_UTF8, 0, argv[i], -1, &argument[0], size, nullptr, nullptr);
        argument.resize(argument.size() - 1);
        arguments.push_back(argument);
    }
    return run(arguments);
}
#else
int main(int argc, char** argv)
{
    return run(std::vector<std::string>(argv, argv + argc));
}
#endif
