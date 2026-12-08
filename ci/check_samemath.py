#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""The core takes its math functions from thirdparty/samemath, never from the platform's libm.

    python3 ci/check_samemath.py               # the sources (format job)
    python3 ci/check_samemath.py --binary CLI  # what a Linux build imports (addon job)

glibc, the Windows CRT and Apple's libm give other last bits for sin, cos, acos, atan2, exp, log,
log10, pow, hypot and cbrt, and those bits change the remesh (docs/TODO.md 2.9b). The source check
fails on a call such as std::sin(x) or sin(x) in the core, the CLI, libQEx and isotropicremesher;
use qm_sin(x) from <samemath.h>. The binary check fails when the program imports one of them (or
complex log, which std::log of a complex number calls), which also covers code the source check
does not read (OpenMesh, Eigen, the standard library's templates).
"""
import os
import re
import subprocess
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))
FUNCTIONS = ["sin", "cos", "tan", "asin", "acos", "atan", "atan2", "sinh", "cosh", "tanh", "exp", "exp2",
             "expm1", "log", "log2", "log10", "log1p", "pow", "hypot", "cbrt", "erf"]
SOURCES = ["src/AutoRemesher", "src/cli", "include/AutoRemesher", "thirdparty/isotropicremesher",
           "thirdparty/libQEx/src", "thirdparty/libQEx/interfaces"]
EXTRA_FILES = ["src/tiny_obj_loader.h"]
# Calls on std::complex are just as platform-dependent.
CALL = re.compile(r"(?<![\w.>~])(?:std::)?(%s)f?\s*\(" % "|".join(FUNCTIONS))
IMPORTED = set(FUNCTIONS) | {f + "f" for f in FUNCTIONS} | {"sincos", "sincosf", "clog", "cpow", "cexp", "cabs",
                                                             "carg", "csqrt"}


def code_lines(path):
    """Lines without comments and string literals, with their numbers."""
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    for number, line in enumerate(text.splitlines(), 1):
        line = re.sub(r'"(\\.|[^"\\])*"', '""', line.split("//")[0])
        if not line.lstrip().startswith("#"):
            yield number, line


def check_sources():
    bad = []
    paths = [os.path.join(ROOT, p) for p in EXTRA_FILES]
    for folder in SOURCES:
        for directory, _, files in os.walk(os.path.join(ROOT, folder)):
            paths += [os.path.join(directory, f) for f in files
                      if f.endswith((".cpp", ".h", ".hh", ".cc")) or "." not in f]
    for path in sorted(paths):
        for number, line in code_lines(path):
            for match in CALL.finditer(line):
                bad.append("%s:%d: %s( -> qm_%s( (<samemath.h>)"
                           % (os.path.relpath(path, ROOT), number, match.group(0).rstrip("( "), match.group(1)))
    return bad


def check_binary(path):
    out = subprocess.run(["nm", "-D", "--undefined-only", path], capture_output=True, text=True, check=True).stdout
    names = {line.split()[-1].split("@")[0] for line in out.splitlines() if line.strip()}
    return ["%s imports %s from the platform's libm" % (os.path.basename(path), name)
            for name in sorted(names & IMPORTED)]


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--binary":
        bad = check_binary(sys.argv[2])
    elif len(sys.argv) == 1:
        bad = check_sources()
    else:
        sys.exit(__doc__)
    for line in bad:
        print(line)
    if bad:
        sys.exit("FAIL: use thirdparty/samemath's qm_* functions (docs/TODO.md 2.9b)")
    print("PASS: no platform math function")


if __name__ == "__main__":
    main()
