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
#ifndef AUTO_REMESHER_GUIDE_REPORT_H
#define AUTO_REMESHER_GUIDE_REPORT_H

#include <AutoRemesher/Remesh>
#include <cstdint>
#include <vector>

namespace AutoRemesher {

// How the output follows each guide (GuideResult in remesh.h): whether an
// edge loop runs along it unbroken, and where it stops.  Measured only, for
// the report; nothing here changes the mesh.  guideEdges are vertex pairs
// into inputPositions (x y z per vertex); pairs out of range are skipped.
std::vector<GuideResult> measureGuides(const std::vector<double>& inputPositions,
    const std::vector<uint32_t>& guideEdges, const RemeshMesh& mesh);

}

#endif
