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

"""Write docs/manual/PANEL-REFERENCE.md from the add-on's code.

Every setting and button of the Quadami panel, in panel order, with its
default, range and tooltip as Blender shows them. The text comes from the
property definitions and operator docstrings in addon/quadami/ (read with ast,
so no Blender is needed); only the grouping and the links to the user guide
are kept here, in SECTIONS.

    python tools/site/panel_reference.py           # rewrite the page
    python tools/site/panel_reference.py --check   # exit 1 if it is out of date

tools/site/tests/test_panel_reference.py runs --check in the `site` CI job, and
fails when a property or operator is added to the add-on without a place in
SECTIONS, so the reference cannot fall behind the panel.
"""

import ast
import os
import sys
import types

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
ADDON = os.path.join(ROOT, "addon", "quadami")
OUT = os.path.join(ROOT, "docs", "manual", "PANEL-REFERENCE.md")
GUIDE = "../USER-GUIDE.md"

# (heading, where it is in the panel, user guide anchor, entries). An entry is
# "prop:<RemeshSettings property>", "op:<operator class>", "object:<Object
# property>" or "pref:<AddonPreferences property>".
SECTIONS = (
    ("Main settings", "Top of the panel, always shown.", "#4-the-settings",
     ("prop:shape", "prop:target_quads", "prop:adaptivity", "prop:sharp_edge_degrees")),
    ("Symmetry", "Under the main settings. Keep and Fit Plane appear once an axis is on; the two buttons "
                 "appear when they apply.", "#symmetry-remesh-one-side-and-mirror-it",
     ("prop:symmetry_x", "prop:symmetry_y", "prop:symmetry_z", "prop:symmetry_side", "prop:symmetry_fit",
      "op:OBJECT_OT_symmetry_from_object", "op:OBJECT_OT_symmetry_check")),
    ("Density Preview", "The box under Symmetry. Grid and Tint appear while a preview is shown.",
     "#density-preview-pick-target-quads-before-you-remesh",
     ("op:OBJECT_OT_density_preview", "op:OBJECT_OT_density_preview_cancel", "prop:preview_grid",
      "prop:preview_tint")),
    ("Follow Marks", "Under the density box: three toggles and Face Sets on its own row.", "#4-the-settings",
     ("prop:follow_marks",)),
    ("Use Modifiers", "Shown only when the active object has modifiers shown in the viewport.",
     "#3-your-first-remesh", ("prop:use_modifiers",)),
    ("Guides", "The Guides section. Mark Guide and Clear Guide appear in Edit Mode, Select Original on a "
               "result.", "#guides-edge-loops-where-you-want-them",
     ("prop:show_guides", "op:OBJECT_OT_quadami_draw_guide", "op:OBJECT_OT_quadami_clear_guides",
      "op:OBJECT_OT_quadami_mark_guide", "op:OBJECT_OT_quadami_select_source")),
    ("Advanced", "Folded section; click its header to open it.", "#4-the-settings",
     ("prop:resolution", "prop:anisotropy", "prop:edge_scaling", "prop:smooth_normal_degrees",
      "prop:quad_smoothing", "prop:surface_fit")),
    ("Keep from Original", "Folded section; click its header to open it.", "#3-your-first-remesh",
     ("prop:keep_attributes", "prop:keep_uvs")),
    ("Remesh and Cancel", "Under the settings. Cancel replaces Remesh while a run is going.",
     "#3-your-first-remesh", ("op:OBJECT_OT_remesh_quads", "op:OBJECT_OT_remesh_quads_cancel")),
    ("Result, hints and fold repair", "Shown under Remesh when the selected object is a Quadami result, or "
                                      "when a warning offers a fix.",
     "#5-reading-the-result",
     ("object:" + "quadami_source", "op:OBJECT_OT_toggle_original", "op:OBJECT_OT_bake_from_original",
      "op:OBJECT_OT_prepare_bake", "op:OBJECT_OT_copy_report", "op:OBJECT_OT_set_target_quads",
      "op:OBJECT_OT_keep_quads", "prop:flatten_spikes")),
    ("Add-on preferences", "Edit > Preferences > Add-ons > Quadami (click the arrow left of its name).",
     "#install-first-time-and-every-update", ("pref:executable",)),
)

# Operator options the panel sets itself (one operator drawn as two buttons):
# described in NOTES instead of as an option.
PANEL_SET = {("OBJECT_OT_quadami_mark_guide", "clear")}

# Where a button sits when the section's line does not say it, and links to the
# part of the guide that explains it best.
NOTES = {
    "OBJECT_OT_quadami_mark_guide": (None, "Edit Mode only. Beside it, **Clear Guide** takes the selected "
                                           "edges out of a guide."),
    "OBJECT_OT_bake_from_original": ("#10-textures-keep-or-bake", None),
    "OBJECT_OT_prepare_bake": ("#10-textures-keep-or-bake", None),
    "OBJECT_OT_copy_report": ("#9-troubleshooting", "In the result box."),
    "OBJECT_OT_set_target_quads": ("#6-warnings-and-what-to-do",
                                   "The **Set <count>** button of the Raise Target Quads hint, after parts "
                                   "were lost, and of the low-target warning."),
    "OBJECT_OT_keep_quads": ("#6-warnings-and-what-to-do", "The **X** / **Keep These Quads** button beside "
                             "**Set <count>**."),
    "flatten_spikes": ("#8-folded-input-and-repair-folds",
                       "In the box shown when the input has folds, next to **Repair Folds and Re-run** "
                       "(the Remesh button with folds repaired first)."),
    "pref:executable": ("#which-version-do-i-have-the-build-line",
                        "Leave empty. Below it the preferences show **Using: .../autoremesher-cli** and the "
                        "build line; the same build line is at the bottom of the panel."),
}


def _source(name):
    with open(os.path.join(ADDON, name), encoding="utf-8") as f:
        return ast.parse(f.read(), name)


def _constants(tree):
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                out[node.targets[0].id] = ast.literal_eval(node.value)
            except ValueError:
                pass
    return out


class _Code:
    """The add-on's property definitions and operators, read without Blender."""

    def __init__(self):
        files = sorted(f for f in os.listdir(ADDON) if f.endswith(".py"))
        self.trees = {f: _source(f) for f in files}
        names = _constants(self.trees["names.py"])
        self.namespace = {"worker": types.SimpleNamespace(**_constants(self.trees["worker.py"])),
                          "format": format, "ID": names["ID"], "NAME": names["NAME"]}
        for f in files:
            self.namespace.update({k: v for k, v in _constants(self.trees[f]).items()
                                   if k not in self.namespace})
        self.settings, self.preferences, self.operators, self.object_props = {}, {}, {}, {}
        for tree in self.trees.values():
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    bases = [ast.unparse(b) for b in node.bases]
                    if node.name == "RemeshSettings":
                        self.settings = self._props(node)
                    elif "bpy.types.AddonPreferences" in bases:
                        self.preferences = self._props(node)
                    elif "bpy.types.Operator" in bases:
                        self.operators[node.name] = node
                elif isinstance(node, ast.Call) and ast.unparse(node.func) == "setattr" and len(node.args) == 3 \
                        and ast.unparse(node.args[0]) == "bpy.types.Object":
                    self.object_props[self.namespace["ID"] + "_source"] = self._call(node.args[2])

    def value(self, node):
        try:
            return ast.literal_eval(node)
        except ValueError:
            return eval(compile(ast.Expression(node), "<addon>", "eval"), {"__builtins__": {}}, self.namespace)

    def _call(self, call):
        kind = ast.unparse(call.func).split(".")[-1]
        keywords = {k.arg: k.value for k in call.keywords if k.arg}
        out = {"kind": kind}
        for key in ("name", "default", "min", "max", "description", "items", "options"):
            if key in keywords:
                try:
                    out[key] = self.value(keywords[key])
                except Exception:  # noqa: BLE001 - a computed value (update=...), not documented
                    pass
        return out

    def _props(self, cls):
        out = {}
        for node in cls.body:
            if isinstance(node, ast.AnnAssign) and isinstance(node.annotation, ast.Call):
                out[node.target.id] = self._call(node.annotation)
        return out

    def operator(self, name):
        cls = self.operators[name]
        attrs = {}
        for node in cls.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                try:
                    attrs[node.targets[0].id] = self.value(node.value)
                except Exception:  # noqa: BLE001
                    pass
        doc = ast.get_docstring(cls) or ""
        props = {k: v for k, v in self._props(cls).items() if "HIDDEN" not in v.get("options", ())}
        return attrs.get("bl_label", name), " ".join(doc.split()), props


def _number(value):
    if isinstance(value, bool):
        return "on" if value else "off"
    if isinstance(value, float):
        return ("%g" % value)
    if isinstance(value, int):
        return format(value, ",")
    return str(value)


def _default(prop):
    kind, default = prop["kind"], prop.get("default")
    if kind == "BoolProperty":
        return "on" if default else "off"
    if kind == "EnumProperty":
        items = {i[0]: i[1] for i in prop.get("items", ())}
        if isinstance(default, (set, frozenset)):
            return ", ".join(items[k] for k in sorted(default, key=list(items).index)) or "none"
        return items.get(default, "first item")
    if kind == "StringProperty":
        return "empty" if not default else "`%s`" % default
    if kind == "PointerProperty":
        return "set by Remesh"
    return _number(default if default is not None else 0)


def _range(prop):
    if "min" in prop or "max" in prop:
        return "%s to %s" % (_number(prop.get("min", "")), _number(prop.get("max", "")))
    if prop["kind"] == "EnumProperty":
        many = "ENUM_FLAG" in prop.get("options", ())
        return ("any of: " if many else "") + " / ".join(i[1] for i in prop["items"])
    return ""


def _sentence(text):
    text = text.strip()
    return text if text.endswith((".", "!", "?")) else text + "."


def _cell(text):
    return text.replace("|", "\\|").replace("\n", " ")


def _choices(prop):
    if prop["kind"] != "EnumProperty":
        return ""
    return " ".join("**%s**: %s." % (i[1], i[2].rstrip(".")) for i in prop["items"] if len(i) > 2 and i[2])


def render():
    code = _Code()
    used = set()
    lines = [
        "<!--",
        "SPDX-License-Identifier: GPL-3.0-or-later",
        "Copyright (C) 2026 Quadami contributors",
        "",
        "Generated by tools/site/panel_reference.py from addon/quadami/. Do not edit by hand:",
        "change the add-on's tooltips or the script, then run it again (CI checks this file is current).",
        "-->",
        "",
        "# Quadami panel reference",
        "",
        "Every setting and button of the Quadami panel (3D Viewport > **N** sidebar > **Quadami** tab), in the "
        "order the panel shows them, with its default and its tooltip as Blender shows it. It is generated "
        "from the add-on's code, so it always matches the version in this repository. **When** to change "
        "a setting, what it costs and its known limits are in the [user guide](%s); each section links to "
        "the part that explains it. Install: [user guide §2](%s#2-install-and-update)." % (GUIDE, GUIDE),
        "",
        "Contents: " + " · ".join("[%s](#%s)" % (s[0], _slug(s[0])) for s in SECTIONS),
        "",
    ]
    for title, where, anchor, entries in SECTIONS:
        lines += ["## %s" % title, "", "%s More: [user guide](%s%s)." % (where, GUIDE, anchor), "",
                  "| Name | Default | Range or choices | What it does (tooltip) |", "|---|---|---|---|"]
        for entry in entries:
            kind, name = entry.split(":", 1)
            used.add(entry)
            note_key = entry if entry in NOTES else name
            link, note = NOTES.get(note_key, (None, None))
            extra = []
            if kind == "op":
                label, doc, props = code.operator(name)
                text = doc
                for pname, prop in props.items():
                    if (name, pname) in PANEL_SET:
                        continue
                    extra.append("Option **%s**, default %s%s" % (
                        prop.get("name", pname), _default(prop),
                        (": " + _choices(prop)) if _choices(prop) else "."))
                row = ("**%s** (button)" % label, "–", "–", text)
            else:
                source = {"prop": code.settings, "pref": code.preferences, "object": code.object_props}[kind]
                if name not in source:
                    raise SystemExit("panel_reference: %s is listed in SECTIONS but not defined in addon/quadami"
                                     % entry)
                prop = source[name]
                text = prop.get("description", "")
                choices = _choices(prop)
                if choices:
                    extra.append(choices)
                unit = "°" if name.endswith("_degrees") else ""
                row = ("**%s**" % prop.get("name", name), _default(prop) + unit,
                       (_range(prop).replace(" to ", unit + " to ") + unit) if _range(prop) else "–", text)
            if note:
                extra.append(note)
            if link:
                extra.append("See [user guide](%s%s)." % (GUIDE, link))
            body = " ".join(_sentence(t) for t in [row[3]] + extra if t.strip())
            lines.append("| %s |" % " | ".join(_cell(c) for c in row[:3] + (body,)))
        lines.append("")
    _check_complete(code, used)
    return "\n".join(lines)


def _slug(title):
    return "".join(c for c in title.lower().replace(" ", "-") if c.isalnum() or c == "-")


def _check_complete(code, used):
    every = {"prop:" + k for k in code.settings} | {"pref:" + k for k in code.preferences} | \
            {"op:" + k for k in code.operators} | {"object:" + k for k in code.object_props}
    missing = sorted(every - used)
    if missing:
        raise SystemExit("panel_reference: not in SECTIONS (add each where the panel shows it): "
                         + ", ".join(missing))


def main(argv):
    text = render() + "\n"
    if "--check" in argv:
        try:
            with open(OUT, encoding="utf-8") as f:
                current = f.read()
        except FileNotFoundError:
            current = ""
        if current != text:
            print("panel_reference: %s is out of date; run python tools/site/panel_reference.py"
                  % os.path.relpath(OUT, ROOT), file=sys.stderr)
            return 1
        return 0
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(text)
    print("panel_reference: wrote %s" % os.path.relpath(OUT, ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
