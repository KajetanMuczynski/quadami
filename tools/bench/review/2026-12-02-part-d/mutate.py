# SPDX-License-Identifier: GPL-3.0-or-later
"""Does the reviewer's checker have teeth? Known faults put into one blade solve; each must be reported."""
import sys, json, copy, collections
import gridcheck as G
E, C = G.E, G.C
run='/home/claude/ar-work/runs/7d1b6062a7c5+e9f4d5ca'
name,index,record=next(iter(E.records(run,'axe')))
g=E.parse(record['tgeom']); dump=json.loads(record['tq_dump'])
mesh=E.Split(g).build()
s=E.snap(mesh); stuv=E.snap.tuv
arms={'split':(mesh.tris,mesh.parent,mesh.tuv,mesh.arc_of,mesh.node_vertex),'snap':(s[0],s[1],stuv,s[2],s[3])}
def A(arm, g=g, **over):
    tris,parent,tuv,arc_of,nv=arms[arm]
    d=dict(tris=tris,parent=parent,arc_of=arc_of,node_vertex=nv,pos=mesh.pos); d.update(over)
    return G.check_embedding(g,d['pos'],d['tris'],d['parent'],d['arc_of'],d['node_vertex'],[])
def B(arm, mut=None, g=g, dump=dump):
    tris,parent,tuv,arc_of,nv=arms[arm]
    badA,numA,emb=G.check_embedding(g,mesh.pos,tris,parent,arc_of,nv,[])
    maps=C.CellMaps(g,mesh.pos,tris,tuv,arc_of,nv,dump,5).run()
    if mut: mut(maps)
    notes=[]
    bad,num=G.check_maps(g,dump,record,mesh.pos,tris,arc_of,nv,maps,emb,notes)
    return bad,notes[:2]
for arm in ('split','snap'):
    tris,parent,tuv,arc_of,nv=arms[arm]
    print('==',arm,'clean A:',dict(A(arm)[0]),'clean B:',dict(B(arm)[0]))
    # A1 drop one arc edge
    e=next(iter(arc_of)); ao=dict(arc_of); del ao[e]
    print('A drop an arc edge ->',dict(A(arm,arc_of=ao)[0]))
    # A2 relabel one arc edge to the neighbouring arc
    ao=dict(arc_of); ao[e]=(ao[e]+1)%len(g['arcs'])
    print('A relabel an arc edge ->',dict(A(arm,arc_of=ao)[0]))
    # A3 swap direction flag of one step in a tracer cell
    g2=copy.deepcopy(g); a,d,c=g2['cells'][5][0]; g2['cells'][5][0]=(a,1-d,c)
    print('A tracer cell direction flipped ->',dict(A(arm,g=g2)[0]))
    # A4 swap two steps of a tracer cell (same set, other cyclic order)
    g2=copy.deepcopy(g); big=max(range(len(g2['cells'])),key=lambda i:len(g2['cells'][i])); st=g2['cells'][big]; st[0],st[2]=st[2],st[0]
    print('A tracer cell order changed, same set ->',dict(A(arm,g=g2)[0]), '| author check:',dict(E.check(g2,mesh.pos,tris,arc_of,nv)[0]))
    # A5 turn one triangle over
    t2=list(tris); a,b,c=t2[7]; t2[7]=(a,c,b)
    print('A a triangle turned over ->',dict(A(arm,tris=t2)[0]))
    # A6 move an inserted vertex off its face
    p2=list(mesh.pos); w=next(v for t in tris for v in t if v>=len(g['pos'])); p2[w]=(p2[w][0]+1e-3,p2[w][1],p2[w][2]+1e-3)
    print('A an inserted vertex moved 1e-3 ->',dict(A(arm,pos=p2)[0]))
    # A7 move a node to another vertex
    nv2=dict(nv); n=next(iter(nv2)); nv2[n]=tris[0][0]
    print('A a node on another vertex ->',dict(A(arm,node_vertex=nv2)[0]))
    # B1 shift one cell by half
    def m1(maps):
        o=maps.out[3]; 
        for c in o[1]: o[1][c]=(o[1][c][0]+0.5,o[1][c][1])
    print('B a cell shifted by 0.5 ->',B(arm,m1))
    # B2 stretch one cell's u by (W+1)/W
    def m2(maps):
        o=maps.out[3]; W=max(p[0] for p in o[1].values())
        for c in o[1]: o[1][c]=(o[1][c][0]*(W+1)/W,o[1][c][1])
    print('B a cell one wider ->',B(arm,m2))
    # B3 mirror one cell
    def m3(maps):
        o=maps.out[3]; W=max(p[0] for p in o[1].values())
        for c in o[1]: o[1][c]=(W-o[1][c][0],o[1][c][1])
    print('B a cell mirrored ->',B(arm,m3))
    # B4 swap two cells' numbers
    def m4(maps):
        a,b=maps.out[3],maps.out[4]
        maps.out[3]=(b[0],)+a[1:]; maps.out[4]=(a[0],)+b[1:]
    print('B two cells numbered as each other ->',B(arm,m4))
    # B5 drop a cell
    def m5(maps): del maps.out[10]
    print('B a cell left out ->',B(arm,m5))
    # B6 move an inner class so that a triangle flips
    def m6(maps):
        o=maps.out[3]; c=next(c for c in o[1] if c not in o[6]); o[1][c]=(o[1][c][0]+50,o[1][c][1])
    print('B an inner vertex thrown out ->',B(arm,m6))
    # B7 a cone's quarters changed in the dump
    d2=copy.deepcopy(dump); k=next(k for k,v in d2['nodes'].items() if v[1]==3); d2['nodes'][k][1]=4
    print('B cone record changed 3->4 ->',B(arm,dump=d2))
    # B8 slide border vertices of one side of one cell (not nodes) by 1e-6
    def m8(maps):
        o=maps.out[3]
        for c,p in o[6].items():
            if abs(p[0]-round(p[0]))>1e-3 and p[1]==0.0: o[1][c]=(p[0]+1e-6,p[1])
    print('B border places slid 1e-6 on one side ->',B(arm,m8))
    # B9 one stage-I number changed
    d2=copy.deepcopy(dump); d2['edges'][0][5]+=1
    print('B one edge number +1 ->',B(arm,dump=d2))
