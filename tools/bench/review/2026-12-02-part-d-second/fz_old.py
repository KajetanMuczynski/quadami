# SPDX-License-Identifier: GPL-3.0-or-later
"""Second reviewer: the first reviewer's count for the OLD firstInversion (1,324 of 12,925), again, from the same generator
(/tmp/disprove_d/fuzz_first, seed fixed in it) but with my own reference (the zero itself, bracketed), read from a pipe."""
import sys
sys.dont_write_bytecode = True
import collections, math
from fractions import Fraction as Fr
sys.path.insert(0, '/tmp/disprove_d2')
from fz_ref import coefficients, first_zero
H = collections.Counter(); n = 0
for line in sys.stdin:
    n += 1
    if n > 300000: break
    v = [float.fromhex(x) for x in line.split()]
    x, s, r = v[:4], v[4:8], v[8]
    a, b, c = coefficients([x[0], x[2], x[1], x[3]], [s[0], s[2], s[1], s[3]])
    z = first_zero(a, b, c)
    if r == math.inf:
        H['returned infinity'] += 1; H['infinity although a zero exists'] += z is not None; continue
    rel = c/sum(Fr(q)*Fr(q) for q in x)
    bucket = '>= 1e-8' if rel >= Fr(1, 10**8) else ('1e-12..1e-8' if rel >= Fr(1, 10**12) else '< 1e-12')
    H[('finite', bucket)] += 1
    if z is None:
        H[('finite although no zero', bucket)] += 1; continue
    lim = Fr(0.9*r)
    if lim >= z[1]: H[('0.9 x bound at or past the first zero', bucket)] += 1
    elif lim >= z[0]: H[('undecided', bucket)] += 1
    if Fr(r) > z[1]*(1 + Fr(1, 10**9)): H[('bound more than 1e-9 too large', bucket)] += 1
print('lines', n - 1 if n > 300000 else n)
for k in sorted(H, key=str): print(k, H[k])
