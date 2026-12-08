#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Quadami contributors
#
# Re-creates src/ from a musl release tarball (see README.md for the version and its SHA-256):
#   sh thirdparty/samemath/import.sh musl-1.2.4.tar.gz
# Copies the math functions the core calls and renames them (sin -> qm_sin, __sin -> qm__sin), so
# they never clash with the platform's libm, and pins the fused multiply-add paths off.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
tarball=$1
expected=7a35eae33d5372a7c0da1188de798726f68825513b7ae3ebe97aaaa52114f039
actual=$( (sha256sum "$tarball" 2>/dev/null || shasum -a 256 "$tarball") | cut -d' ' -f1)
[ "$actual" = "$expected" ] || { echo "SHA-256 mismatch: $actual" >&2; exit 1; }
work=$(mktemp -d)
tar xzf "$tarball" -C "$work"
m=$work/musl-1.2.4
files="sin cos __sin __cos __rem_pio2 __rem_pio2_large acos atan atan2 exp exp_data log log_data log10
pow pow_data hypot cbrt __math_oflow __math_uflow __math_xflow __math_divzero __math_invalid"
rm -f "$here"/src/*.c "$here"/src/*_data.h
for f in $files; do cp "$m/src/math/$f.c" "$here/src/$f.c"; done
for h in exp_data log_data pow_data; do cp "$m/src/math/$h.h" "$here/src/$h.h"; done
cp "$m/COPYRIGHT" "$here/COPYRIGHT"
for p in "$here"/src/*.c "$here"/src/*_data.h; do
    sed -i.bak -E \
        -e 's/#include "libm\.h"/#include "qm_libm.h"/' \
        -e 's/\b__(sin|cos|rem_pio2_large|rem_pio2|math_oflow|math_uflow|math_xflow|math_divzero|math_invalid|exp_data|log_data|pow_log_data)\b/qm__\1/g' \
        -e 's/\b(sin|cos|acos|atan|atan2|exp|log|log10|pow|hypot|cbrt)\(/qm_\1(/g' \
        -e 's/__FP_FAST_FMA/QM_FP_FAST_FMA/g' \
        -e '/#include <features.h>/d' \
        "$p"
    rm -f "$p.bak"
    # Files that include only <math.h> get the private header too (double_t, QM_FP_FAST_FMA).
    grep -q 'qm_libm.h' "$p" || sed -i.bak -e '1i\
#include "qm_libm.h"' "$p"
    rm -f "$p.bak"
done
rm -rf "$work"
echo "imported $(ls "$here"/src/*.c | wc -l) files"
