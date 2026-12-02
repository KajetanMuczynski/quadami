# SPDX-License-Identifier: GPL-3.0-or-later
import collections, math
from fractions import Fraction as Fr
H=collections.Counter(); H2=collections.Counter(); worst=None
lines=open('/tmp/disprove_d/fuzz.txt').read().split('\n')[:300000]
for line in lines:
    v=[float.fromhex(x) for x in line.split()]
    x,s,r=v[:4],v[4:8],v[8]
    if r==float('inf'): continue
    X=[Fr(q) for q in x]; S=[Fr(q) for q in s]
    c=X[0]*X[3]-X[2]*X[1]; b=X[0]*S[3]+S[0]*X[3]-X[2]*S[1]-S[2]*X[1]; a=S[0]*S[3]-S[2]*S[1]
    p=lambda t: a*t*t+b*t+c
    def root_in(L):
        if p(L)<=0: return True
        if a>0:
            tv=-b/(2*a)
            if 0<tv<L and p(tv)<=0: return True
        return False
    rel=float(c/sum(q*q for q in X))
    bucket='det/|J|^2 >= 1e-8' if rel>=1e-8 else ('1e-12..1e-8' if rel>=1e-12 else '< 1e-12')
    H[('all',bucket)]+=1
    if root_in(Fr(0.9*r)):
        H[('0.9 bound past first zero',bucket)]+=1
        if rel>=1e-12 and (worst is None or rel>worst[0]): worst=(rel,line)
    elif root_in(Fr(r)*(1-Fr(1,10**9))):
        # how much too large
        # first zero exactly: bisection on (0, r)
        lo,hi=Fr(0),Fr(r)
        for _ in range(80):
            mid=(lo+hi)/2
            if root_in(mid): hi=mid
            else: lo=mid
        over=float(Fr(r)/hi-1)
        H[('bound too large by <10% but >1e-9',bucket, 'over<1e-6' if over<1e-6 else ('over<1e-3' if over<1e-3 else 'over>=1e-3'))]+=1
for k in sorted(H,key=str): print(k,H[k])
print('largest det/|J|^2 with 0.9 bound past first zero, among >=1e-12:',worst)
