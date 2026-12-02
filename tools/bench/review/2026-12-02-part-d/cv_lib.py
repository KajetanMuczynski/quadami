# SPDX-License-Identifier: GPL-3.0-or-later
"""Claim C: the driver against the reviewer's own energy, determinants and end-state flips. Blade, all 20 solves, both arms, three rules."""
import sys, json, os, subprocess, collections, math
from fractions import Fraction as Fr
import numpy as np
import gridcheck as G
E, C = G.E, G.C
run='/home/claude/ar-work/runs/7d1b6062a7c5+e9f4d5ca'
EPS=1e-10

def chi(d): return np.where(d>=0, .5*(d+np.sqrt(EPS*EPS+d*d)), .5*EPS*EPS/(np.sqrt(EPS*EPS+d*d)-d))
def energy(target, weight, cur):
    """target, cur: (n,3,2). Returns (energy, det J per triangle)."""
    e1=target[:,1]-target[:,0]; e2=target[:,2]-target[:,0]
    dS=e1[:,0]*e2[:,1]-e1[:,1]*e2[:,0]
    c1=cur[:,1]-cur[:,0]; c2=cur[:,2]-cur[:,0]
    # J = [c1 c2] [e1 e2]^-1 ; inverse of S = 1/dS [[e2y,-e2x],[-e1y,e1x]]
    j00=(c1[:,0]*e2[:,1]-c2[:,0]*e1[:,1])/dS; j01=(-c1[:,0]*e2[:,0]+c2[:,0]*e1[:,0])/dS
    j10=(c1[:,1]*e2[:,1]-c2[:,1]*e1[:,1])/dS; j11=(-c1[:,1]*e2[:,0]+c2[:,1]*e1[:,0])/dS
    d=j00*j11-j01*j10
    f=j00*j00+j01*j01+j10*j10+j11*j11
    per=weight*(f+d*d+1.0)/chi(d)
    return math.fsum(per), d, dS
def read_problem(path):
    with open(path) as f:
        nvar=int(f.readline()); x=np.array(f.readline().split(),dtype=float); ntri=int(f.readline())
        rows=np.array(f.read().split(),dtype=float).reshape(ntri,19)
    assert len(x)==nvar
    return x, rows
def current(rows, x):
    const=rows[:,7::2].reshape(-1,3,2); idx=rows[:,8::2].astype(int).reshape(-1,3,2)
    cur=const.copy(); m=idx>=0; cur[m]+=x[idx[m]]
    return cur
def exact_flips(cur, thresh=1e-6):
    c1=cur[:,1]-cur[:,0]; c2=cur[:,2]-cur[:,0]; a=c1[:,0]*c2[:,1]-c1[:,1]*c2[:,0]
    flips=int((a<=-thresh).sum()); exact=0
    for i in np.nonzero(np.abs(a)<thresh)[0]:
        p=[(Fr(float(cur[i,k,0])),Fr(float(cur[i,k,1]))) for k in range(3)]
        s=(p[1][0]-p[0][0])*(p[2][1]-p[0][1])-(p[1][1]-p[0][1])*(p[2][0]-p[0][0])
        flips+= s<=0; exact+=1
    return flips, exact, float(a.min())
