#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Build the bench driver from this checkout, or another tree (Ubuntu 24.04, x86_64).
#
#   tools/bench/build.sh <work-dir>
#
# Environment:
#   AR_SOURCE_DIR=<dir>   tree to build instead of this checkout (e.g. a pristine upstream clone)
#   SKIP_APT=1            do not install system packages
#   JOBS=<n>              parallel compile jobs (default: all cores; use 2 on a laptop)
#
# Produces in <work-dir>:
#   app/autoremesher                   only for a tree with autoremesher.pro (upstream AutoRemesher):
#                                      its Qt app (qmake, release), headless CLI for ab.py run --app
#   build/ar_bench                     driver, core as it is in the source tree
#   venv/                              Python with the metrics and mesh generator packages
# ab.py builds autoremesher-cli itself, per git ref.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
src="$(cd "${AR_SOURCE_DIR:-$here/../..}" && pwd)"
work="$(mkdir -p "${1:?usage: build.sh <work-dir>}" && cd "$1" && pwd)"
jobs="${JOBS:-$(nproc)}"

# 1. System packages; Qt only for an upstream tree. Upstream's README lists libqt5multimedia5-dev,
#    which does not exist on Ubuntu 24.04 (and its .pro does not use QtMultimedia), so it is left out.
qt=0; [ -f "$src/autoremesher.pro" ] && qt=1
if [ "${SKIP_APT:-0}" != 1 ]; then
    pkgs=(build-essential cmake git libtbb-dev linux-tools-generic python3-venv)
    [ "$qt" = 1 ] && pkgs+=(qt5-qmake qtbase5-dev libqt5opengl5-dev qttools5-dev-tools libqt5svg5-dev libgl1-mesa-dev)
    sudo apt-get update
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y "${pkgs[@]}"
fi

# 2. Upstream's Qt app, out of tree (only when the tree has one).
if [ "$qt" = 1 ]; then
    mkdir -p "$work/app"
    (cd "$work/app" && qmake "$src/autoremesher.pro" && make -j"$jobs")
fi

# 3. Pristine driver (same sources and release flags as the shipped build).
cmake -S "$here/bench" -B "$work/build-pristine" -DAR_SOURCE_DIR="$src"
cmake --build "$work/build-pristine" -j"$jobs"
mkdir -p "$work/build"
ln -sf "$work/build-pristine/ar_bench" "$work/build/ar_bench"

# 4. Python for metrics and mesh generation.
python3 -m venv "$work/venv"
"$work/venv/bin/pip" install -q numpy scipy libigl manifold3d scikit-image
echo "Built in $work."
[ "$qt" = 1 ] && echo "The Qt app's headless mode needs QT_QPA_PLATFORM=offscreen on a machine without a display."
exit 0
