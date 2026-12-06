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
    """A node's inputs: bpy's collection has get() as a dict does, and
    iterates over the sockets, not their names."""

    def __iter__(self):
        return iter(self.values())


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


def feeding(kind, source=None, image=True, tree=None, name="Color"):
    """A node whose one input (name) is fed by source."""
    link = None if source is None else NS(from_node=source, from_socket=NS(name="Color"))
    return NS(type=kind, inputs=Inputs({name: socket(name, link)}), image=object() if image else None,
              node_tree=tree)


def normal_map(source):
    return feeding("NORMAL_MAP", source)


class UsesNormalMap(unittest.TestCase):
    def test_image_into_normal_map(self):
        image = feeding("TEX_IMAGE", name="Vector")
        self.assertTrue(textures.uses_normal_map([material(image, normal_map(image))]))

    def test_through_reroute_and_group(self):
        image = feeding("TEX_IMAGE", name="Vector")
        reroute = feeding("REROUTE", image, name="Input")
        self.assertTrue(textures.uses_normal_map([material(normal_map(reroute))]))
        group = feeding("GROUP", tree=NS(nodes=[image]), name="Input")
        self.assertTrue(textures.uses_normal_map([material(normal_map(group))]))
        inner = NS(nodes=[normal_map(image)])
        self.assertTrue(textures.uses_normal_map([material(feeding("GROUP", tree=inner))]))

    def test_not_a_normal_map(self):
        image = feeding("TEX_IMAGE", name="Vector")
        self.assertFalse(textures.uses_normal_map([material(normal_map(None))]))
        self.assertFalse(textures.uses_normal_map([material(normal_map(feeding("TEX_IMAGE", image=False)))]))
        self.assertFalse(textures.uses_normal_map([material(normal_map(feeding("RGB", name="Input")))]))
        self.assertFalse(textures.uses_normal_map([material(image), None]))
        self.assertFalse(textures.uses_normal_map([material(normal_map(image), use_nodes=False)]))


class NeedsNormalMapNote(unittest.TestCase):
    def test_cases(self):
        image = feeding("TEX_IMAGE", name="Vector")
        bumpy = material(normal_map(image))
        source = mesh([bumpy, None])
        self.assertTrue(textures.needs_normal_map_note(source, source, True))
        self.assertFalse(textures.needs_normal_map_note(source, source, False))
        # A result: by its own materials, whatever the setting is now.
        self.assertTrue(textures.needs_normal_map_note(source, mesh([bumpy]), False))
        self.assertFalse(textures.needs_normal_map_note(source, mesh([]), True))
        baked = material(normal_map(feeding("TEX_IMAGE", name="Vector")))
        self.assertFalse(textures.needs_normal_map_note(source, mesh([baked]), True))


def shader_socket(name="Shader", source=None):
    link = None if source is None else NS(from_node=source)
    return NS(name=name, type="SHADER", is_linked=link is not None, links=[link] if link else [])


def shader(kind, *inputs):
    return NS(type=kind, inputs=Inputs({str(i): s for i, s in enumerate(inputs)}))


def output(source, active=True):
    return NS(type="OUTPUT_MATERIAL", is_active_output=active,
              inputs=Inputs(Surface=shader_socket("Surface", source)))


def named(name, *nodes, use_nodes=True):
    return NS(name=name, use_nodes=use_nodes, node_tree=NS(nodes=list(nodes)))


class UnbakeableMaterials(unittest.TestCase):
    def test_principled_and_diffuse_bake(self):
        principled = shader("BSDF_PRINCIPLED")
        self.assertEqual(textures.unbakeable_materials([named("a", principled, output(principled)), None]), [])
        diffuse = shader("BSDF_DIFFUSE")
        mix = shader("MIX_SHADER", NS(name="Fac", type="VALUE", is_linked=False, links=[]),
                     shader_socket(source=principled), shader_socket(source=diffuse))
        self.assertEqual(textures.unbakeable_materials([named("b", mix, output(mix))]), [])

    def test_emission_group_or_empty_surface(self):
        emission = shader("EMISSION")
        self.assertEqual(textures.unbakeable_materials([named("glow", emission, output(emission))]), ["glow"])
        mix = shader("MIX_SHADER", shader_socket(source=shader("BSDF_PRINCIPLED")), shader_socket(source=emission))
        self.assertEqual(textures.unbakeable_materials([named("half", output(mix))]), ["half"])
        self.assertEqual(textures.unbakeable_materials([named("group", output(shader("GROUP")))]), ["group"])
        self.assertEqual(textures.unbakeable_materials([named("empty", output(None))]), ["empty"])
        self.assertEqual(textures.unbakeable_materials([named("no output", shader("BSDF_PRINCIPLED"))]),
                         ["no output"])

    def test_active_output_wins(self):
        principled, emission = shader("BSDF_PRINCIPLED"), shader("EMISSION")
        tree = named("two", output(emission, active=False), output(principled))
        self.assertEqual(textures.unbakeable_materials([tree]), [])

    def test_nodes_off(self):
        self.assertEqual(textures.unbakeable_materials([named("old", use_nodes=False)]), [])


class NeedsPaintMaterial(unittest.TestCase):
    def test_cases(self):
        plain = named("Material", shader("BSDF_PRINCIPLED"))
        self.assertTrue(textures.needs_paint_material([], True))
        self.assertTrue(textures.needs_paint_material([plain, None], True))
        self.assertFalse(textures.needs_paint_material([plain], False))
        self.assertFalse(textures.needs_paint_material([named("paint", NS(type="VERTEX_COLOR"))], True))
        self.assertFalse(textures.needs_paint_material([named("attr", NS(type="ATTRIBUTE"))], True))
        self.assertFalse(textures.needs_paint_material([plain, material(node("TEX_IMAGE"))], True))
        group = NS(type="GROUP", node_tree=NS(nodes=[NS(type="VERTEX_COLOR")]))
        self.assertFalse(textures.needs_paint_material([named("grouped", group)], True))


if __name__ == "__main__":
    unittest.main()
