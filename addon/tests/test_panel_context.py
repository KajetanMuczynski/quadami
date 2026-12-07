# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Tests of the panel's notes about the object around it (panel_context.py), without Blender."""

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "quadami"))
import panel_context  # noqa: E402


class BlockerTest(unittest.TestCase):
    def test_ready(self):
        self.assertIsNone(panel_context.blocker("Cube", "MESH", "OBJECT"))

    def test_reasons(self):
        self.assertIn("Select a mesh", panel_context.blocker(None, None, "OBJECT"))
        self.assertIn("Sculpt Mode", panel_context.blocker("Head", "MESH", "SCULPT"))
        self.assertIn("Edit Mode", panel_context.blocker("Head", "MESH", "EDIT_MESH"))
        self.assertIn("Some New Mode", panel_context.blocker("Head", "MESH", "SOME_NEW_MODE"))
        text = panel_context.blocker("Text", "FONT", "OBJECT")
        self.assertIn("is a text", text)
        self.assertIn("Convert > Mesh", text)
        self.assertIn("is not a mesh", panel_context.blocker("Lamp", "LIGHT", "OBJECT"))
        # The object's type comes first: a curve in Edit Mode needs converting anyway.
        self.assertIn("is a curve", panel_context.blocker("Path", "CURVE", "EDIT_CURVE"))


class OthersTest(unittest.TestCase):
    def test_note(self):
        self.assertIsNone(panel_context.others_note("Cube", 0))
        self.assertTrue(panel_context.others_note("Cube", 1).endswith("1 other selected object"))
        self.assertTrue(panel_context.others_note("Cube", 3).endswith("3 other selected objects"))


class FingerprintTest(unittest.TestCase):
    def test_changes(self):
        positions = np.arange(24, dtype=np.float32)
        sizes = np.array([4, 4], dtype=np.int32)
        base = panel_context.fingerprint(positions, sizes)
        self.assertEqual(base, panel_context.fingerprint(positions.copy(), sizes.copy()))
        moved = positions.copy()
        moved[5] = np.nextafter(moved[5], np.float32(100))
        self.assertNotEqual(base, panel_context.fingerprint(moved, sizes))
        self.assertNotEqual(base, panel_context.fingerprint(positions, np.array([4, 3], dtype=np.int32)))
        self.assertNotEqual(base, panel_context.fingerprint(positions[:21], sizes))


if __name__ == "__main__":
    unittest.main()
