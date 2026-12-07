/* SPDX-License-Identifier: GPL-3.0-or-later
 * Copyright (C) 2026 Quadami contributors
 *
 * Stands in for musl's internal libm.h (src/internal/libm.h) for the functions in this folder:
 * the same macros and helpers, written for GCC, Clang and MSVC alike. Type punning goes through
 * memcpy, which every compiler turns into a register move. */
#ifndef QM_LIBM_H
#define QM_LIBM_H

#include <float.h>
#include <math.h>
#include <stdint.h>
#include <string.h>

#include "../include/samemath.h"

/* The point of this library: the same bits on every platform. musl takes a fused multiply-add path
 * where the target has one (__FP_FAST_FMA: arm64 always, x86 only with -mfma), and that path rounds
 * differently, so it stays off everywhere. The build also compiles these files with
 * -ffp-contract=off (CMakeLists.txt, autoremesher.pro). */
#define QM_FP_FAST_FMA 0
#define TOINT_INTRINSICS 0
#define WANT_ROUNDING 1
#define issignaling_inline(x) 0

#if defined(FLT_EVAL_METHOD) && FLT_EVAL_METHOD != 0
#error "samemath needs FLT_EVAL_METHOD 0 (SSE2 or arm64 arithmetic, not x87)"
#endif

#define hidden

#if defined(__GNUC__)
#define predict_true(x) __builtin_expect(!!(x), 1)
#define predict_false(x) __builtin_expect(x, 0)
#else
#define predict_true(x) (x)
#define predict_false(x) (x)
#endif

static inline double eval_as_double(double x)
{
	double y = x;
	return y;
}

static inline double fp_barrier(double x)
{
	volatile double y = x;
	return y;
}

static inline void fp_force_eval(double x)
{
	volatile double y;
	y = x;
	(void)y;
}

#define FORCE_EVAL(x) fp_force_eval((double)(x))

static inline uint64_t asuint64(double f)
{
	uint64_t i;
	memcpy(&i, &f, sizeof i);
	return i;
}

static inline double asdouble(uint64_t i)
{
	double f;
	memcpy(&f, &i, sizeof f);
	return f;
}

#define EXTRACT_WORDS(hi, lo, d) \
	do { \
		uint64_t __u = asuint64(d); \
		(hi) = (uint32_t)(__u >> 32); \
		(lo) = (uint32_t)__u; \
	} while (0)

#define GET_HIGH_WORD(hi, d) \
	do { \
		(hi) = (uint32_t)(asuint64(d) >> 32); \
	} while (0)

#define GET_LOW_WORD(lo, d) \
	do { \
		(lo) = (uint32_t)asuint64(d); \
	} while (0)

#define INSERT_WORDS(d, hi, lo) \
	do { \
		(d) = asdouble(((uint64_t)(hi) << 32) | (uint32_t)(lo)); \
	} while (0)

#define SET_HIGH_WORD(d, hi) INSERT_WORDS(d, hi, (uint32_t)asuint64(d))
#define SET_LOW_WORD(d, lo) INSERT_WORDS(d, asuint64(d) >> 32, lo)

int qm__rem_pio2_large(double *x, double *y, int e0, int nx, int prec);
int qm__rem_pio2(double x, double *y);
double qm__sin(double x, double y, int iy);
double qm__cos(double x, double y);

double qm__math_xflow(uint32_t sign, double y);
double qm__math_uflow(uint32_t sign);
double qm__math_oflow(uint32_t sign);
double qm__math_divzero(uint32_t sign);
double qm__math_invalid(double x);

#endif
