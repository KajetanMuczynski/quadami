/*
 *  Copyright (C) 2026 Quadami contributors
 *
 *  This program is free software: you can redistribute it and/or modify
 *  it under the terms of the GNU General Public License as published by
 *  the Free Software Foundation, either version 3 of the License, or
 *  (at your option) any later version.
 *
 *  This program is distributed in the hope that it will be useful,
 *  but WITHOUT ANY WARRANTY; without even the implied warranty of
 *  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 *  GNU General Public License for more details.
 *
 *  You should have received a copy of the GNU General Public License
 *  along with this program.  If not, see <https://www.gnu.org/licenses/>.
 *
 *  SPDX-License-Identifier: GPL-3.0-or-later
 */
// Untangler::firstZeroOfDeterminant (research, TODO 5.7 part D, rule P6) on
// cases whose answer is known, and on the cases a review found it wrong on:
// a determinant lost in rounding, sizes that overflow, values that are not
// numbers.
#include <AutoRemesher/Untangler>
#include <cmath>
#include <cstdio>
#include <limits>

using AutoRemesher::Untangler;

static int failures = 0;

static void expect(bool ok, const char* what)
{
    if (!ok) {
        std::printf("FAILED: %s\n", what);
        ++failures;
    }
}

int main()
{
    const double infinity = std::numeric_limits<double>::infinity();
    // det = delta - t: the first zero is delta, and the bound is never after it.
    for (double delta : { 1.0, 1e-8, 1e-200 }) {
        const double j[4] = { 1.0, 0.0, 0.0, delta }, d[4] = { 0.0, 0.0, 0.0, -1.0 };
        const double t = Untangler::firstZeroOfDeterminant(j, d);
        expect(t <= delta && t >= .999999 * delta, "a linear determinant: the bound is its zero, from below");
    }
    // det = (1 - t)(2 - t): the first zero is 1.
    {
        const double j[4] = { 1.0, 0.0, 0.0, 2.0 }, d[4] = { -1.0, 0.0, 0.0, -1.0 };
        const double t = Untangler::firstZeroOfDeterminant(j, d);
        expect(t <= 1.0 && t >= .999999, "a quadratic with two positive zeros: the first one");
    }
    // det = (1 + t)^2 and det = 1 + t^2: never zero.
    {
        const double j[4] = { 1.0, 0.0, 0.0, 1.0 }, grow[4] = { 1.0, 0.0, 0.0, 1.0 }, turn[4] = { 0.0, -1.0, 1.0, 0.0 };
        expect(Untangler::firstZeroOfDeterminant(j, grow) == infinity, "a step that only enlarges has no zero");
        expect(Untangler::firstZeroOfDeterminant(j, turn) == infinity, "a step that only turns has no zero");
    }
    // A determinant of about 1 between entries of 1e8: it cannot be told from
    // zero in double precision, so no step is vouched for.
    {
        const double j[4] = { 1e8, 1e8, 1e8, 1e8 + 1e-8 }, d[4] = { 0.0, 0.0, 0.0, -1.0 };
        expect(Untangler::firstZeroOfDeterminant(j, d) == 0.0, "a determinant lost in rounding gives 0");
    }
    // Already inverted, not a number, sizes that overflow.
    {
        const double inverted[4] = { 1.0, 0.0, 0.0, -1.0 }, d[4] = { 0.0, 0.0, 0.0, 1.0 };
        expect(Untangler::firstZeroOfDeterminant(inverted, d) == 0.0, "an inverted start gives 0");
        const double nan = std::numeric_limits<double>::quiet_NaN();
        const double j[4] = { 1.0, 0.0, 0.0, 1.0 }, bad[4] = { nan, 0.0, 0.0, 0.0 }, huge[4] = { 1e200, 0.0, 0.0, -1e200 };
        expect(Untangler::firstZeroOfDeterminant(j, bad) == 0.0, "a step that is not a number gives 0");
        expect(Untangler::firstZeroOfDeterminant(j, huge) == 0.0, "a step whose square overflows gives 0");
        const double big[4] = { 1e200, 0.0, 0.0, 1e200 };
        expect(Untangler::firstZeroOfDeterminant(big, d) >= 1e100, "a start of size 1e200 that a step only enlarges has no zero within reach");
    }
    // The zeros do not depend on the common size of J and D: the same case
    // at sizes from 2^-900 to 2^900 gives the same bound, bit for bit (a
    // second review found the first version wrong below 1e-77).
    {
        const double j[4] = { 1.25, 0.5, -0.75, 2.0 }, d[4] = { -1.5, 0.25, 0.5, -1.0 };
        const double reference = Untangler::firstZeroOfDeterminant(j, d);
        // det = 2.875 - 4.3125 t + 1.375 t^2, first zero at 0.96133...
        expect(reference > 0.9613 && reference < 0.9614, "the size case has its bound just under the first zero");
        for (int power : { -900, -500, -300, -260, 260, 300, 500, 900 }) {
            double sj[4], sd[4];
            for (int entry = 0; entry < 4; ++entry) {
                sj[entry] = std::ldexp(j[entry], power);
                sd[entry] = std::ldexp(d[entry], power);
            }
            expect(Untangler::firstZeroOfDeterminant(sj, sd) == reference, "the bound does not depend on the common size");
        }
        // A step far smaller than the start: the zero is far away, and the
        // bound must not be past it; a start far smaller than the step: no
        // step is vouched for or the bound is tiny.
        const double tiny[4] = { -1e-200, 0.0, 0.0, 0.0 }, unit[4] = { 1.0, 0.0, 0.0, 1.0 };
        const double far = Untangler::firstZeroOfDeterminant(unit, tiny);
        expect(far <= 1e200, "a tiny step: the bound is not past the zero at 1e200");
        const double small[4] = { 1e-200, 0.0, 0.0, 1e-200 }, shrink[4] = { -1.0, 0.0, 0.0, 0.0 };
        expect(Untangler::firstZeroOfDeterminant(small, shrink) <= 1e-200, "a tiny start: the bound is not past the zero at 1e-200");
    }
    // Random steps against a finer evaluation: det(J + s t D) stays positive
    // for s < 1 in long double, also for starts close to singular. Only where
    // long double is wider than double (not MSVC, not arm64 macOS).
    if (std::numeric_limits<long double>::digits > 60) {
        unsigned long long state = 88172645463325252ULL;
        const auto uniform = [&]() {
            state ^= state << 13;
            state ^= state >> 7;
            state ^= state << 17;
            return (double)(state >> 11) / 9007199254740992.0 * 2.0 - 1.0;
        };
        int wrong = 0, vouched = 0;
        for (int trial = 0; trial < 200000; ++trial) {
            const double tilt = std::pow(10.0, -12.0 * std::fabs(uniform()));
            double j[4] = { 1.0 + uniform(), uniform(), 0.0, 0.0 }, d[4];
            j[2] = j[0] * (1.0 + uniform()) + tilt * uniform();
            j[3] = j[1] * (j[2] / (j[0] != 0.0 ? j[0] : 1.0)) + tilt;
            for (double& value : d)
                value = uniform();
            const double t = Untangler::firstZeroOfDeterminant(j, d);
            if (!(t > 0.0) || t == infinity)
                continue;
            ++vouched;
            for (long double share : { 0.25L, 0.5L, 0.9L, 0.999L }) {
                const long double s = share * (long double)t;
                const long double value = ((long double)j[0] + s * d[0]) * ((long double)j[3] + s * d[3])
                    - ((long double)j[1] + s * d[1]) * ((long double)j[2] + s * d[2]);
                wrong += !(value > 0.0L);
            }
        }
        std::printf("random starts with a bound: %d, points before the bound that are not positive: %d\n", vouched, wrong);
        expect(vouched > 1000, "the random cases vouch for some steps");
        expect(0 == wrong, "no point before the bound is inverted");
    }
    if (0 == failures)
        std::printf("untangler_step: all cases pass\n");
    return failures;
}
