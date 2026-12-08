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

// The core takes its math functions from thirdparty/samemath (musl) so that Linux, Windows and
// macOS, x86-64 and arm64, compute the same bits (docs/TODO.md 2.9b). This test pins those bits:
// it hashes the results of every function on 200,000 arguments spread over the ranges the core
// uses and beyond, and compares with one constant. A different hash on one platform means that
// platform's build of samemath differs (contraction, an FMA path, x87), and its remeshes will too.
// It also checks that each result is within 2 ulp of the platform's own libm (4 for cbrt; a sanity check on
// the import, not on bits).

#include <samemath.h>

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>

namespace {

uint64_t bits(double x)
{
    uint64_t u;
    std::memcpy(&u, &x, sizeof u);
    return u;
}

// Distance in units in the last place, for finite values of the same sign.
uint64_t ulps(double a, double b)
{
    if (std::isnan(a) && std::isnan(b))
        return 0;
    if (a == b)
        return 0;
    if (std::isnan(a) || std::isnan(b) || std::signbit(a) != std::signbit(b))
        return UINT64_MAX;
    const uint64_t x = bits(std::fabs(a)), y = bits(std::fabs(b));
    return x > y ? x - y : y - x;
}

struct Random {
    uint64_t state = 0x9e3779b97f4a7c15ull;
    uint64_t next()
    {
        state ^= state << 13;
        state ^= state >> 7;
        state ^= state << 17;
        return state;
    }
    // Uniform in [lo, hi), built from integers only, so every platform draws the same doubles.
    double uniform(double lo, double hi) { return lo + (hi - lo) * ((double)(next() >> 11) / 9007199254740992.0); }
};

struct Check {
    const char* name;
    uint64_t hash = 0xcbf29ce484222325ull;
    uint64_t worst = 0;
    double worstArgument = 0.0;
    void add(double result, double reference, double argument)
    {
        hash = (hash ^ bits(result)) * 0x100000001b3ull;
        const uint64_t u = ulps(result, reference);
        if (u > worst) {
            worst = u;
            worstArgument = argument;
        }
    }
};

}

int main()
{
    const int n = 20000;
    Random random;
    Check checks[] = { { "sin" }, { "cos" }, { "acos" }, { "atan" }, { "atan2" }, { "exp" }, { "log" },
        { "log10" }, { "pow" }, { "hypot" }, { "cbrt" } };
    uint64_t total = 0xcbf29ce484222325ull;
    for (int i = 0; i < n; ++i) {
        // Angles as the frame field and sizing see them, plus large ones for the argument reduction.
        const double angle = i % 10 ? random.uniform(-8.0, 8.0) : random.uniform(-1e6, 1e6);
        checks[0].add(qm_sin(angle), std::sin(angle), angle);
        checks[1].add(qm_cos(angle), std::cos(angle), angle);
        const double c = random.uniform(-1.0, 1.0);
        checks[2].add(qm_acos(c), std::acos(c), c);
        const double t = random.uniform(-50.0, 50.0);
        checks[3].add(qm_atan(t), std::atan(t), t);
        const double y = random.uniform(-3.0, 3.0), x = random.uniform(-3.0, 3.0);
        checks[4].add(qm_atan2(y, x), std::atan2(y, x), y);
        const double e = random.uniform(-700.0, 700.0);
        checks[5].add(qm_exp(e), std::exp(e), e);
        // Two statements: the order in which a call's arguments are evaluated differs by compiler.
        const double mantissa = random.uniform(0.5, 1.0);
        const double p = std::ldexp(mantissa, (int)(random.next() % 200) - 100);
        checks[6].add(qm_log(p), std::log(p), p);
        checks[7].add(qm_log10(p), std::log10(p), p);
        const double b = random.uniform(0.0, 4.0), ex = random.uniform(-3.0, 3.0);
        checks[8].add(qm_pow(b, ex), std::pow(b, ex), b);
        const double hx = random.uniform(-1e3, 1e3), hy = random.uniform(-1e-3, 1e3);
        checks[9].add(qm_hypot(hx, hy), std::hypot(hx, hy), hx);
        const double r = random.uniform(-1e9, 1e9);
        checks[10].add(qm_cbrt(r), std::cbrt(r), r);
    }
    bool ok = true;
    for (const Check& check : checks) {
        std::printf("%-6s hash %016llx  worst %llu ulp at %.17g\n", check.name, (unsigned long long)check.hash,
            (unsigned long long)check.worst, check.worstArgument);
        total = (total ^ check.hash) * 0x100000001b3ull;
        // glibc's cbrt is itself up to 3 ulp off (musl's is within 1 ulp of the true value).
        const uint64_t allowed = std::strcmp(check.name, "cbrt") == 0 ? 4 : 2;
        if (check.worst > allowed) {
            std::printf("FAIL: %s is more than %llu ulp from the platform's libm\n", check.name, (unsigned long long)allowed);
            ok = false;
        }
    }
    const uint64_t expected = 0x1f8992009be7e093ull;
    std::printf("total  %016llx (expected %016llx)\n", (unsigned long long)total, (unsigned long long)expected);
    if (total != expected) {
        std::printf("FAIL: samemath gives other bits on this platform than on the reference\n");
        ok = false;
    }
    return ok ? 0 : 1;
}
