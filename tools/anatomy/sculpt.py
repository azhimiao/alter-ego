"""Training mannequin details: replace scan cap with a clean parametric mask."""
from __future__ import annotations
import numpy as np
from scipy import sparse
from modelio import Geometry, combine, HEIGHT
from breath import smoothstep


def clip(mesh, cut, top):
    """Cut a transverse section at the neck, preserving the original winding."""
    keep = mesh.p[:,1] >= cut if top else mesh.p[:,1] <= cut
    mask = keep[mesh.f].sum(axis=1)
    verts = list(mesh.p)
    faces = list(mesh.f[mask == 3])
    cut_points = {}
    for tri in mesh.f[(mask>0)&(mask<3)]:
        poly = []
        for a,b in zip(tri,np.roll(tri,-1)):
            if keep[a]:
                poly.append(a)
            if keep[a] != keep[b]:
                edge = tuple(sorted([a,b]))
                if edge not in cut_points:
                    p,q = mesh.p[[a,b]]
                    r = (cut-p[1]) / (q[1]-p[1])
                    cut_points[edge] = len(verts)
                    verts.append(p + r*(q-p))
                poly.append(cut_points[edge])
        for k in range(1,len(poly)-1):
            faces.append([poly[0],poly[k],poly[k+1]])
    out = Geometry(np.asarray(verts), np.asarray(faces)).compact()
    edges = np.vstack([out.f[:,[0,1]],out.f[:,[1,2]],out.f[:,[2,0]]])
    plane = np.abs(out.p[:,1]-cut)<1e-8
    edges = edges[plane[edges].all(axis=1)]
    chain = dict(edges)
    a = next(iter(chain))
    band=[]
    while a in chain:
        band.append(a)
        a=chain.pop(a)
    assert not chain and a==band[0], "Expected one neck opening"
    return out,np.asarray(band,dtype=int)


def refit(p,sex):
    if sex=="female":
        return p
    q=p.copy()
    h=p[:,1]
    s=smoothstep(1.395,1.46,h)
    q[:,0]*=1.245-.126*s
    q[:,1]=1.71943+(h-1.62)*1.084
    q[:,2]=p[:,2]*1.105 - .009 - .0068*smoothstep(1.5,1.604,h)
    return q


def zipper(trunk, h, b, t):
    """Connect independent rings by a shortest-next-diagonal zipper."""
    p=np.vstack([trunk.p,h.p])
    t=t[::-1]+len(trunk.p)
    b=np.roll(b,-np.argmax(p[b,0]))
    t=np.roll(t,-np.argmin(np.linalg.norm(p[t]-p[b[0]],axis=1)))
    f=[]
    i=j=0
    while i<len(b) or j<len(t):
        base,top=b[i%len(b)],t[j%len(t)]
        nb,nt=b[(i+1)%len(b)],t[(j+1)%len(t)]
        if i==len(b) or (j<len(t) and np.linalg.norm(p[nt]-p[base])<np.linalg.norm(p[nb]-p[top])):
            f.append([base,top,nt])
            j+=1
        else:
            f.append([base,top,nb])
            i+=1
    return Geometry(p,np.vstack([trunk.f,h.f+len(trunk.p),np.asarray(f)]))


def headroom(points,sex):
    """Clearance in the synthetic collar, helmet and cheek plates."""
    x,y,z = points.T.copy()
    h = y - (1.485 if sex=="male" else 1.408)
    neck = np.exp(-.5*(h/.028)**2)
    below = np.exp(-.5*((h+.045)/.037)**2)
    front = smoothstep(-.023,.026,z)
    scale = smoothstep(.010,.070,h)*(1-smoothstep(.168,.213,h))
    points[:,0] *= 1 + (.041 if sex=="male" else .055)*scale + .053*neck + .026*below
    points[:,2] += scale*(.060*z+.0009) + front*(.0076*neck+.0033*below)
    return points


def clean_mask(body,face,sex):
    # Keep a soft band for the neckline, preserve expression and eye openings.
    cut=1.474 if sex=="male" else 1.383
    shell,b=clip(body,cut,False)
    mask,t=clip(face,1.402,True)
    mask.p=refit(mask.p,sex)
    mesh=zipper(shell,mask,b,t)
    p=mesh.p
    # Smooth the join and reduce the microfaceting of the volumetric shell.
    w1 = 1-smoothstep(.016,.038,np.abs(p[:,1]-(cut+.009)))
    for i in range(15):
        w = .7*w1
        if i<6:
            w=np.maximum(w,(1-smoothstep(cut+.006,cut+.019,p[:,1]))*.36)
        if i<3:
            w=np.maximum(w,.13)
        before = mesh.p.copy()
        mesh.interpolate(1, .84)
        mesh.p[:] = before+(mesh.p-before)*w[:,None]
    # Restore exactly the declared height while retaining the shoulder line.
    sole = mesh.p[:,1].min()
    mesh.p[:,1]-=sole*(1-smoothstep(0,.08,mesh.p[:,1]))
    mesh.p[:,1]+=(HEIGHT[sex]-mesh.p[:,1].max())*smoothstep(cut,cut+.2,mesh.p[:,1])
    mesh.p = headroom(mesh.p,sex)
    mesh.n = None
    return mesh
