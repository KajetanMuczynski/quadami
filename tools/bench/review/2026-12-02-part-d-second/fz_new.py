# SPDX-License-Identifier: GPL-3.0-or-later
"""Second reviewer, part D: Untangler::firstZeroOfDeterminant (today's untangler.cpp, through fz_harness) against exact
arithmetic. Claim to disprove: the returned value is never larger than the true first zero.

    fz_new.py SEED CASES_PER_MODE
"""
import sys
sys.dont_write_bytecode = True
import collections, math, random, subprocess
from fractions import Fraction as Fr
sys.path.insert(0, '/tmp/disprove_d2')
from fz_ref import coefficients, first_zero, zero_before, has_positive_zero
seed, per = int(sys.argv[1]), int(sys.argv[2])
rng = random.Random(seed)
U = lambda: rng.uniform(-1.0, 1.0)
cases = []

def valid(j):
    try:
        return Fr(j[0])*Fr(j[3]) - Fr(j[1])*Fr(j[2]) > 0
    except (OverflowError, ValueError):
        return False

def randJ():
    while True:
        j = [U() for _ in range(4)]
        if valid(j): return j

def near_singular(k):
    while True:
        j = [U(), U(), U(), 0.0]
        if j[0] == 0.0: continue
        delta = 10.0**(-k) * rng.uniform(0.3, 1.0) * rng.choice((1, -1))
        j[3] = j[1]*j[2]/j[0]*(1.0 + delta)
        if valid(j): return j
        j[3] = j[1]*j[2]/j[0]*(1.0 - delta)
        if valid(j): return j

for _ in range(per):
    cases.append(('generic', randJ(), [U()*10.0**rng.uniform(-3, 3) for _ in range(4)]))
for _ in range(per):
    k = rng.uniform(1, 16.5)
    cases.append(('near-singular start', near_singular(k), [U()*10.0**rng.uniform(-3, 1) for _ in range(4)]))
for _ in range(per):  # near-singular start and a step that takes it through zero within about one step
    k = rng.uniform(1, 16.5); j = near_singular(k)
    t = rng.uniform(0.05, 2.0); a_, b_, k_ = U(), U(), U()
    target = [a_, k_*a_, b_, k_*b_]  # rank one
    cases.append(('near-singular start, step to a flat J', j, [(target[q]-j[q])/t for q in range(4)]))
for _ in range(per):  # as the first reviewer's mode 4: a step to a rank-one J, nudged
    j = randJ(); t = 0.05 + 0.9*abs(U()); a_, b_, k_ = U(), U(), U()
    target = [a_, k_*a_, b_, k_*b_]; s = 10.0**rng.randint(-12, 3)
    cases.append(('step to a flat J, nudged', j, [(target[q]-j[q])/t*(1.0 + s*1e-6*U()) for q in range(4)]))
made = 0
while made < per // 2:  # near double zero, by bisection between a step with two zeros and one with none
    j = randJ()
    def disc(d):
        a, b, c = coefficients(j, d); return a, b, b*b - 4*a*c
    d0 = d1 = None
    for _ in range(200):
        d = [U()*3 for _ in range(4)]; a, b, dd = disc(d)
        if a > 0 and b < 0 and dd > 0 and d0 is None: d0 = d
        if a > 0 and dd < 0 and d1 is None: d1 = d
        if d0 and d1: break
    if not (d0 and d1): continue
    lo, hi = 0.0, 1.0
    mix = lambda m: [(1.0-m)*d0[q] + m*d1[q] for q in range(4)]
    for _ in range(70):
        mid = .5*(lo+hi)
        if mid == lo or mid == hi: break
        if disc(mix(mid))[2] >= 0: lo = mid
        else: hi = mid
    scale = 10.0**rng.uniform(-2, 2)
    for label, m in (('near double zero (zeros exist)', lo), ('near double zero (just none)', hi)):
        d = mix(m)
        cases.append((label, [x for x in j], d))
        e = list(d); q = rng.randrange(4); e[q] = math.nextafter(e[q], rng.choice((-math.inf, math.inf)))
        cases.append((label + ', one ulp off', list(j), e))
        cases.append((label + ', scaled', [x*scale for x in j], [x*scale for x in d]))
    made += 1
for _ in range(per):
    sj = 10.0**rng.uniform(-150, 150); sd = sj*10.0**rng.uniform(-6, 6)
    j = randJ()
    cases.append(('large or tiny magnitudes, step comparable', [x*sj for x in j], [U()*sd for _ in range(4)]))
for _ in range(per // 2):
    sj = 10.0**rng.uniform(-150, 150); sd = 10.0**rng.uniform(-150, 150)
    j = randJ()
    cases.append(('large or tiny magnitudes, step unrelated', [x*sj for x in j], [U()*sd for _ in range(4)]))
for _ in range(per):
    sj = 10.0**rng.uniform(-164, -150); sd = sj*10.0**rng.uniform(-2, 2)
    j = [x*sj for x in randJ()]
    if not valid(j): continue
    cases.append(('products near or under the smallest normal number', j, [U()*sd for _ in range(4)]))
for _ in range(per // 2):
    sj = 10.0**rng.uniform(150, 154.2); sd = sj*10.0**rng.uniform(-2, 2)
    cases.append(('products near overflow', [x*sj for x in randJ()], [U()*sd for _ in range(4)]))
for _ in range(per // 2):  # no zero: D a positive multiple of J, or a + b >= 0 kind
    j = randJ(); k = 10.0**rng.uniform(-3, 3)
    cases.append(('no zero: step a positive multiple of J', j, [x*k for x in j]))
for _ in range(per // 2):
    j = randJ(); r = [[U(), U()], [U(), U()]]
    # D = J R with R = I-ish positive: det(J + tD) = det J det(I + tR); R with real positive eigen part
    R = [[abs(r[0][0]), r[0][1]], [-r[0][1], abs(r[1][1])]]
    D = [j[0]*R[0][0] + j[1]*R[1][0], j[0]*R[0][1] + j[1]*R[1][1], j[2]*R[0][0] + j[3]*R[1][0], j[2]*R[0][1] + j[3]*R[1][1]]
    cases.append(('no zero expected: step J R, R with positive real parts', j, D))
for _ in range(per // 2):  # a = 0 exactly: D of rank one with small whole numbers times a power of two
    j = randJ(); p, q, r_, s_ = (rng.randint(-8, 8) for _ in range(4)); e = 2.0**rng.randint(-20, 20)
    cases.append(('det D exactly 0', j, [p*r_*e, p*s_*e, q*r_*e, q*s_*e]))
for _ in range(per // 2):
    j = [float(rng.randint(-6, 6)) for _ in range(4)]
    if not valid(j): continue
    cases.append(('small whole numbers', j, [float(rng.randint(-6, 6)) for _ in range(4)]))
for _ in range(per // 2):  # a step far larger than J: the zero is tiny
    j = randJ(); sd = 10.0**rng.uniform(3, 160)
    cases.append(('step far larger than J', j, [U()*sd for _ in range(4)]))
for _ in range(200):
    j = randJ(); d = [U() for _ in range(4)]
    w = rng.choice((math.inf, -math.inf, math.nan)); q = rng.randrange(8)
    (j if q < 4 else d)[q % 4] = w
    cases.append(('a value not finite', j, d))

text = ''.join(' '.join(float.hex(x) if math.isfinite(x) else repr(x) for x in j + d) + '\n' for _, j, d in cases)
done = subprocess.run(['nice', '-n', '10', '/tmp/disprove_d2/fz_harness'], input=text, capture_output=True, text=True)
results = [float.fromhex(l) if 'x' in l else float(l) for l in done.stdout.split()]
assert len(results) == len(cases), (len(results), len(cases))
T = collections.defaultdict(collections.Counter)
examples = collections.defaultdict(list)
slack = collections.defaultdict(list)
eps_bound = Fr(1, 10**9)
for (label, j, d), r in zip(cases, results):
    t = T[label]; t['cases'] += 1
    if label == 'a value not finite':
        t['returned 0' if r == 0.0 else ('returned infinity' if r == math.inf else 'returned something else')] += 1
        if r != 0.0 and len(examples[label]) < 3: examples[label].append((j, d, r))
        continue
    a, b, c = coefficients(j, d)
    if not c > 0:
        t['start not valid (left out)'] += 1; continue
    if r != r or r < 0.0:
        t['VIOLATION: NaN or negative'] += 1; continue
    zero = first_zero(a, b, c)
    jj = sum(Fr(x)*Fr(x) for x in j)
    rel = c/jj
    well = rel >= Fr(1, 10**6)
    normal = all(x == 0.0 or 1e-140 < abs(x) < 1e140 for x in j + d)
    t['a zero exists'] += zero is not None
    if r == 0.0:
        t['returned 0'] += 1
        t['returned 0, det/|J|^2 >= 1e-6'] += well
        t['returned 0, det/|J|^2 >= 1e-6 and all values in 1e-140..1e140'] += well and normal
        if well and normal and len(examples[label]) < 3: examples[label].append(('zero although well-conditioned', [x.hex() for x in j], [x.hex() for x in d], float(zero[0]) if zero else None))
        if zero is not None: slack[label + ' | returned 0: det/|J|^2'].append(float(rel))
        continue
    if r == math.inf:
        t['returned infinity'] += 1
        if zero is not None:
            t['VIOLATION: infinity although a zero exists'] += 1
            t['VIOLATION: ... and that zero is at or below 1'] += zero[1] <= 1
            if len(examples[label]) < 4: examples[label].append(('inf, zero at', float(zero[0]), [x.hex() for x in j], [x.hex() for x in d]))
        assert (zero is not None) == has_positive_zero(a, b, c)
        continue
    R = Fr(r)
    if zero is None:
        t['finite although no zero (allowed: cautious)'] += 1
        assert not zero_before(a, b, c, R)
        continue
    lo, hi = zero
    too_large = R > hi
    route2 = zero_before(a, b, c, R)
    if R > lo and R <= hi and lo != hi:
        t['undecided by route 1 (inside the square-root bracket)'] += 1
    if too_large != route2 and not (lo < R <= hi):
        t['ROUTES DISAGREE'] += 1
    if too_large or route2:
        t['VIOLATION: larger than the first zero'] += 1
        over = float(R/lo - 1)
        t['VIOLATION: ... by more than 10 % (0.9 x it is past the zero)'] += Fr(0.9*r) > hi
        t['VIOLATION: ... and the zero is at or below 1'] += hi <= 1
        if len(examples[label]) < 4: examples[label].append(('too large by', over, 'zero', float(lo), 'returned', r, [x.hex() for x in j], [x.hex() for x in d]))
    else:
        under = float(1 - R/lo)
        slack[label].append(under)
        t['within 1e-12 below'] += under <= 1e-12
        t['1e-12..1e-9 below'] += 1e-12 < under <= 1e-9
        t['1e-9..1e-3 below'] += 1e-9 < under <= 1e-3
        t['more than 1e-3 below'] += under > 1e-3
        t['more than 10 % below'] += under > 0.1
total = collections.Counter()
for label, t in T.items():
    print(f"== {label}: {dict(t)}")
    if slack.get(label):
        s = sorted(slack[label]); print(f"     below the true zero by: median {s[len(s)//2]:.3g}, 99th {s[int(.99*len(s))]:.3g}, max {s[-1]:.3g}")
    k = label + ' | returned 0: det/|J|^2'
    if slack.get(k):
        s = sorted(slack[k]); print(f"     returned 0 although a zero exists: det/|J|^2 of those: min {s[0]:.3g} median {s[len(s)//2]:.3g} max {s[-1]:.3g}")
    for e in examples[label]: print('     e.g.', e)
    total.update(t)
print('TOTAL', dict(total))
