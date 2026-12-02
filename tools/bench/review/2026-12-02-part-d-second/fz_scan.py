# SPDX-License-Identifier: GPL-3.0-or-later
"""Where does firstZeroOfDeterminant start to exceed the true first zero? J = s x (random, det > 0, entries up to 1),
D = s x 10^U(-1,1) x random; 1500 cases per s."""
import sys
sys.dont_write_bytecode = True
import collections, math, random, subprocess
from fractions import Fraction as Fr
sys.path.insert(0, '/tmp/disprove_d2')
from fz_ref import coefficients, first_zero, zero_before
rng = random.Random(5)
U = lambda: rng.uniform(-1.0, 1.0)
exps = [0, -20, -40, -60, -70, -72, -74, -75, -76, -77, -78, -80, -90, -120, -150, -160, 20, 60, 70, 74, 76, 77, 78, 80, 120, 150]
cases = []
for e in exps:
    n = 0
    while n < 1500:
        j = [U() for _ in range(4)]
        if not j[0]*j[3] - j[1]*j[2] > 1e-3: continue
        s = 10.0**e; k = 10.0**rng.uniform(-1, 1)
        j = [x*s for x in j]; d = [U()*s*k for _ in range(4)]
        if Fr(j[0])*Fr(j[3]) - Fr(j[1])*Fr(j[2]) <= 0: continue
        cases.append((e, j, d)); n += 1
text = ''.join(' '.join(float.hex(x) for x in j + d) + '\n' for _, j, d in cases)
res = [float.fromhex(l) if 'x' in l else float(l) for l in subprocess.run(['nice', '-n', '10', '/tmp/disprove_d2/fz_harness'], input=text, capture_output=True, text=True).stdout.split()]
T = collections.defaultdict(collections.Counter); worst = collections.defaultdict(float)
for (e, j, d), r in zip(cases, res):
    a, b, c = coefficients(j, d); z = first_zero(a, b, c); t = T[e]; t['n'] += 1
    t['zero exists'] += z is not None
    if r == 0.0: t['returned 0'] += 1; t['returned 0 although a zero at or below 1 exists'] += z is not None and z[1] <= 1; continue
    if r == math.inf:
        t['V inf although zero'] += z is not None; continue
    if z is None: continue
    assert (Fr(r) > z[1]) == zero_before(a, b, c, Fr(r)) or z[0] < Fr(r) <= z[1]
    if Fr(r) > z[1]:
        t['V too large'] += 1; t['V 0.9 x past the zero, zero <= 1'] += Fr(0.9*r) > z[1] and z[1] <= 1
        worst[e] = max(worst[e], float(Fr(r)/z[0]))
for e in exps:
    print(f"s = 1e{e:+d}: {dict(T[e])}" + (f" worst returned/true {worst[e]:.3g}" if worst[e] else ''))
