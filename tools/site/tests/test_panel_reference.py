# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
"""docs/manual/PANEL-REFERENCE.md must match the add-on's code (panel_reference.py)."""

import ast
import contextlib
import io
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import panel_reference  # noqa: E402


class PanelReferenceTest(unittest.TestCase):
    def test_page_is_current(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            status = panel_reference.main(["--check"])
        self.assertEqual(0, status, err.getvalue() + " (run: python tools/site/panel_reference.py)")

    def test_every_option_and_button_is_listed(self):
        text = panel_reference.render()
        code = panel_reference._Code()
        for name, prop in list(code.settings.items()) + list(code.preferences.items()):
            self.assertIn("**%s**" % prop["name"], text, name)
        for name in code.operators:
            self.assertIn("**%s** (button)" % code.operator(name)[0], text, name)

    def test_a_new_setting_without_a_place_fails(self):
        real = panel_reference._Code.__init__

        def with_extra(self):
            real(self)
            self.settings["new_setting"] = {"kind": "BoolProperty", "name": "New"}
        with mock.patch.object(panel_reference._Code, "__init__", with_extra):
            with self.assertRaises(SystemExit) as caught:
                panel_reference.render()
        self.assertIn("prop:new_setting", str(caught.exception))

    def test_reads_code_without_blender(self):
        # The generator must not import bpy: CI's site job has no Blender.
        tree = ast.parse(open(panel_reference.__file__, encoding="utf-8").read())
        imported = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))
                    for a in n.names}
        self.assertNotIn("bpy", imported)


if __name__ == "__main__":
    unittest.main()
