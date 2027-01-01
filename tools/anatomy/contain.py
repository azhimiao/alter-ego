"""Constrain superficial extremity geometry to the synthetic suit.

This calibration is intentionally limited to display surfaces and their
contacts. It is not intended to estimate joint kinematics or vascular paths.
"""
from __future__ import annotations
import sys
from pathlib import Path

import numpy as np
from scipy import sparse
from scipy.spatial import cKDTree
from trimesh.triangles import closest_point

from modelio import Geometry, combine
from breath import smoothstep
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"nerves"))
from audit_geometry import axis_hits


def travel_veins(g,sex):
    # Correct the conspicuous drift of the superficial leg vein away from
    # the medial aspect of the calf in the second template.
    x,y,z = g.p.T
    depth = np.exp(-.5*((y-.306)/.135)**2-.5*((z+.043)/.036)**2)
    if sex == "female":
        correction = .021*depth*(1-smoothstep(.065,.105,abs(x)))
    else:
        correction = .008*depth*(1-smoothstep(.028,.052,abs(x)))
    g.p[:,0] += np.sign(x)*correction


def nearest_inner(p,tri,tree,normals):
    """Inward movements normal to the closest point of each triangle."""
    options = tree.query(p,k=20)[1]
    candidates = tri[options.ravel()]
    points = closest_point(candidates,np.repeat(p,20,axis=0)).reshape(-1,20,3)
    diff = points - p[:,None]
    dist = np.linalg.norm(diff,axis=2)
    n = np.argmin(dist,axis=1)
    rows = np.arange(len(n))
    target = points[rows,n]
    direction = normals[options[rows,n]]
    return target - .00165*direction - p


def calibrate(parts,sex,cover):
    stems = ("hand","forearm_muscles","arteries_arm","veins_arm","arteries_leg",
             "veins_leg","quadriceps","hamstrings","adductors","gluteal","calf",
             "lower_leg","shin_muscles","foot","chest_muscles","shoulder_muscles",
             "trapezius","neck_muscles","mandible","abdominal_muscles","breast","veins_thorax","arteries_thorax")
    names = sorted(k for k in parts if k.startswith(stems))
    before = {k:parts[k].p.copy() for k in names}
    for name in ("veins_leg_l","veins_leg_r"):
        travel_veins(parts[name],sex)
    g = combine([parts[k] for k in names])
    # Main suit component only. Independently shaded lens inserts do not
    # contribute to the body bounding surface.
    comp = cover.components()
    shell = cover.subset(comp[cover.f[:,0]]==np.bincount(comp).argmax())
    tri = shell.p[shell.f]
    tri = tri[tri[:,:,1].min(1)<1.54]
    normals = np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    normals /= np.maximum(1.e-15,np.linalg.norm(normals,axis=1)[:,None])
    tree = cKDTree(tri.mean(1))
    # Limit the work to the torso and below. The face has oral and orbital
    # cavities and is never fitted from ray parity.
    tested = np.flatnonzero(g.p[:,1] < (1.516 if sex=="male" else 1.430))
    a,b,c = g.f.T
    i,j = np.r_[a,b,c],np.r_[b,c,a]
    adj = sparse.csr_matrix((np.ones(len(i)),(i,j)),shape=(len(g.p),)*2)
    adj = adj+adj.T
    avg = sparse.diags(1/np.maximum(1,np.asarray(adj.sum(1)).ravel())) @ adj
    counts = []
    for round_id in range(6):
        hits = axis_hits(g.p[tested],tri,0)
        outside = tested[(hits[:,0]%2==0)&(hits[:,1]%2==0)]
        counts.append(len(outside))
        if not len(outside):
            break
        offset = nearest_inner(g.p[outside],tri,tree,normals)
        shift = np.zeros_like(g.p)
        shift[outside] = offset
        # Carry displacements across the same branch or small bone only.
        # Sparse adjacency avoids pulling neighbouring fingers together.
        for step in range(6):
            shift = .45*shift+.55*(avg @ shift)
            weight = .53 if round_id==0 else .72 if round_id<3 else .92
            shift[outside] = weight*offset + (1-weight)*shift[outside]
        g.p += shift
    start = 0
    moved = {}
    for name in names:
        part = parts[name]
        part.p = g.p[start:start+len(part.p)]
        start += len(part.p)
        amount = np.linalg.norm(part.p-before[name],axis=1)
        if amount.max()>.0001:
            moved[name]=[int((amount>.0001).sum()),round(1000*float(amount.max()),4)]
    print("  contact fit",sex,counts,"moved",moved,flush=True)
    return dict(exposedBeforeEachPass=counts,verticesOver01mmAndMaxMm=moved)
