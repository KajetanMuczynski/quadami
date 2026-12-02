// SPDX-License-Identifier: GPL-3.0-or-later
// Second reviewer: Untangler::firstZeroOfDeterminant(j, d) on J and D read from stdin (8 numbers per line, strtod: hex floats,
// inf, nan). Prints the result as a hex float. Nothing else is computed here; the exact check is in Python.
#include <AutoRemesher/Untangler>
#include <cstdio>
#include <cstdlib>
#include <cstring>
using namespace AutoRemesher;
int main()
{
    char line[1024];
    while (std::fgets(line, sizeof line, stdin)) {
        double v[8];
        char* p = line;
        int n = 0;
        for (; n < 8; ++n) {
            char* end = nullptr;
            v[n] = std::strtod(p, &end);
            if (end == p)
                break;
            p = end;
        }
        if (n < 8)
            continue;
        const double r = Untangler::firstZeroOfDeterminant(v, v + 4);
        std::printf("%a\n", r);
    }
    return 0;
}
