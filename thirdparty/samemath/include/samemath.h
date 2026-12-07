/* SPDX-License-Identifier: GPL-3.0-or-later
 * Copyright (C) 2026 Quadami contributors
 *
 * The math functions the remesher calls, from musl 1.2.4 (MIT; COPYRIGHT), compiled into the
 * program instead of taken from the platform's libm. glibc, the Windows CRT and Apple's libm differ
 * in the last bits (and glibc and the CRT by CPU, through their FMA paths), and those bits change
 * the remesh (docs/TODO.md 2.9b). These give the same bits on Linux, Windows and macOS, x86-64 and
 * arm64. Call them in every result path instead of std::sin etc.; ci/check_samemath.py enforces it.
 * sqrt, fabs, floor, ceil, round, fma, ldexp, scalbn and remainder are exact by IEEE 754 and stay. */
#ifndef QUADAMI_SAMEMATH_H
#define QUADAMI_SAMEMATH_H

#ifdef __cplusplus
extern "C" {
#endif

double qm_sin(double x);
double qm_cos(double x);
double qm_acos(double x);
double qm_atan(double x);
double qm_atan2(double y, double x);
double qm_exp(double x);
double qm_log(double x);
double qm_log10(double x);
double qm_pow(double x, double y);
double qm_hypot(double x, double y);
double qm_cbrt(double x);

#ifdef __cplusplus
}
#endif

#endif
