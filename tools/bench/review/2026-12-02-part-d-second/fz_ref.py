# SPDX-License-Identifier: GPL-3.0-or-later
"""Exact reference for the first positive zero of det(J + t D) = c + b t + a t^2 (c > 0), two routes.
Route 1: the zero itself, 2c / (sqrt(b^2 - 4ac) - b), with the square root bracketed by an integer square root (2^-256).
Route 2: no square root: is there a zero in (0, L)? by the signs of p(L) and of p at the vertex."""
from fractions import Fraction as Fr
from math import isqrt
K = 256

def coefficients(j, d):
    J = [Fr(x) for x in j]; D = [Fr(x) for x in d]
    c = J[0]*J[3] - J[1]*J[2]
    b = J[0]*D[3] + D[0]*J[3] - J[1]*D[2] - D[1]*J[2]
    a = D[0]*D[3] - D[1]*D[2]
    return a, b, c

def first_zero(a, b, c):
    """None if p has no zero at t > 0, else (lo, hi) Fractions around the first one (lo == hi when exact)."""
    assert c > 0
    if a == 0:
        return (-c/b, -c/b) if b < 0 else None
    disc = b*b - 4*a*c
    if a > 0 and (b >= 0 or disc < 0):
        return None
    n, m = disc.numerator, disc.denominator
    root = isqrt((n*m) << (2*K))
    if root*root == (n*m) << (2*K):
        s_lo = s_hi = Fr(root, m << K)
    else:
        s_lo, s_hi = Fr(root, m << K), Fr(root + 1, m << K)
    return 2*c/(s_hi - b), 2*c/(s_lo - b)

def zero_before(a, b, c, L):
    """Route 2: has p a zero in the open interval (0, L)?  (p(0) = c > 0.)"""
    pL = (a*L + b)*L + c
    if pL < 0:
        return True
    if a > 0 and b < 0:
        tv = -b/(2*a)
        if tv < L and (a*tv + b)*tv + c <= 0:
            return True
    return False

def has_positive_zero(a, b, c):
    return a < 0 or (a == 0 and b < 0) or (a > 0 and b < 0 and b*b - 4*a*c >= 0)
