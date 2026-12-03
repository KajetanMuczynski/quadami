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


"""textures.py on stand-in node trees (no Blender)."""

import os
import sys
import unittest
from types import SimpleNamespace as NS

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "quadami"))
import textures  # noqa: E402


class Inputs(dict):
    """A node's inputs: bpy's collection has get() as a dict does."""


def socket(name="Vector", link=None):
    return NS(name=name, is_linked=link is not None, links=[link] if link else [])


def node(kind, vector_from=None, output="UV", image=True, tree=None):
    link = None if vector_from is None else NS(from_node=vector_from, from_socket=NS(name=output))
    return NS(type=kind, inputs=Inputs(Vector=socket(link=link)), image=object() if image else None, node_tree=tree)


def material(*nodes, use_nodes=True):
    return NS(use_nodes=use_nodes, node_tree=NS(nodes=list(nodes)))


def mesh(materials, uv_maps=1):
    return NS(materials=materials, uv_layers=[object()] * uv_maps)


class UsesUvImages(unittest.TestCase):
    def test_plain_image_texture(self):
        self.assertTrue(textures.uses_uv_images([material(node("TEX_IMAGE"))]))

    def test_no_image_or_no_texture(self):
        self.assertFalse(textures.uses_uv_images([material(node("TEX_IMAGE", image=False))]))
        self.assertFalse(textures.uses_uv_images([material(node("BSDF_PRINCIPLED")), None]))
        self.assertFalse(textures.uses_uv_images([]))

    def test_coordinates(self):
        generated = node("TEX_COORD")
        self.assertFalse(textures.uses_uv_images([material(node("TEX_IMAGE", generated, "Generated"))]))
        self.assertTrue(textures.uses_uv_images([material(node("TEX_IMAGE", generated, "UV"))]))
        mapping = node("MAPPING", generated, "Object")
        self.assertFalse(textures.uses_uv_images([material(node("TEX_IMAGE", mapping, "Vector"))]))
        self.assertTrue(textures.uses_uv_images([material(node("TEX_IMAGE", node("UVMAP"), "UV"))]))

    def test_node_group(self):
        group = node("GROUP", tree=NS(nodes=[node("TEX_IMAGE")]))
        self.assertTrue(textures.uses_uv_images([material(group)]))
        self.assertFalse(textures.uses_uv_images([material(node("GROUP", tree=None))]))

    def test_nodes_off(self):
        self.assertFalse(textures.uses_uv_images([material(node("TEX_IMAGE"), use_nodes=False)]))


class NeedsUvWarning(unittest.TestCase):
    def test_cases(self):
        textured = mesh([material(node("TEX_IMAGE"))])
        self.assertTrue(textures.needs_uv_warning(textured, textured, True, False))
        self.assertFalse(textures.needs_uv_warning(textured, textured, True, True))
        self.assertFalse(textures.needs_uv_warning(textured, textured, False, False))
        no_uvs = mesh(textured.materials, uv_maps=0)
        self.assertFalse(textures.needs_uv_warning(no_uvs, no_uvs, True, False))
        # A result shown: warn until it has a UV map of its own.
        self.assertTrue(textures.needs_uv_warning(textured, mesh([], uv_maps=0), True, False))
        self.assertFalse(textures.needs_uv_warning(textured, mesh([], uv_maps=1), True, False))


if __name__ == "__main__":
    unittest.main()
