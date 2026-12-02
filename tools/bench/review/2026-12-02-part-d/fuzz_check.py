# SPDX-License-Identifier: GPL-3.0-or-later
import sys, collections
from fractions import Fraction as Fr
C=collections.Counter(); ex=[]
lines=open('/tmp/disprove_d/fuzz.txt').read().split('\n')
for ln,line in enumerate(lines):
    if not line: continue
    t=line.split(); 
    try: v=[float.fromhex(x) for x in t]
    except ValueError: v=[float(x) if 'n' in x else float.fromhex(x) for x in t]
    x,s,r=v[:4],v[4:8],v[8]
    extreme = ln>=len(lines)-5
    if any(q!=q for q in s):
        C['nan step -> '+str(r)]+=1; continue
    X=[Fr(q) for q in x]; S=[Fr(q) for q in s]
    c=X[0]*X[3]-X[2]*X[1]; b=X[0]*S[3]+S[0]*X[3]-X[2]*S[1]-S[2]*X[1]; a=S[0]*S[3]-S[2]*S[1]
    assert c>0
    p=lambda t: a*t*t+b*t+c
    C['cases']+=1
    def root_in(L):  # is there a zero of p in (0, L] ?
        if p(L)<=0: return True
        if a>0:
            tv=-b/(2*a)
            if 0<tv<L and p(tv)<=0: return True
        return False
    if r==float('inf'):
        C['returned infinity']+=1
        # any positive root at all?
        has = (a<0) or (a==0 and b<0) or (a>0 and b<0 and b*b-4*a*c>=0)
        if has:
            C['infinity although a positive root exists']+=1
            within1 = root_in(Fr(1))
            C['... and that root is at or below 1 (a full step would be taken blind)']+=within1
            if len(ex)<6: ex.append(('inf but root', line, 'root<=1' if within1 else 'root>1'))
        continue
    R=Fr(r)
    # the bound used is 0.9 r; "too large" if p has a zero in (0, 0.9 r]
    if root_in(Fr(0.9*r)):
        C['0.9 x bound already past the first zero']+=1
        if len(ex)<6: ex.append(('too large', line))
    # raw bound: zero strictly before r(1-1e-12)?
    if root_in(R*(1-Fr(1,10**9))):
        C['bound more than 1e-9 (relative) too large']+=1
        C['   of those with start det below 1e-12 |J|^2']+= c < Fr(1,10**12)*sum(q*q for q in X)
        if len(ex)<6: ex.append(('rel 1e-9 too large', line))
    if not root_in(R*(1+Fr(1,10**9))):
        C['bound more than 1e-9 too small (no zero up to it)']+=1
for k,v in C.items(): print(k,v)
for e in ex: print(e)
print('last four lines (extremes):'); print('\n'.join(lines[-5:]))
