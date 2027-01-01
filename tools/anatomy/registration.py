"""Fit BodyParts3D 4.3 additions into the second atlas coordinate system.

The two templates are related by spatial interpolation, not independent
individuals. Orientation checks are numerical samples, not a medical validation.
"""
from __future__ import annotations

from pathlib import Path
import sys

import numpy as np
from scipy.interpolate import RBFInterpolator
from scipy.spatial import cKDTree
from scipy.spatial.distance import cdist

from modelio import Geometry
from plan import HEAD, REMAP, LEGS

# Reuse our sibling extension's vertex pairing and regularisation algorithms.
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "nerves"))
from calibrate import fit_samples, regularise
from build import warp as nerve_warp


def pairs(raw):
    samples = list(fit_samples(raw))
    m = np.concatenate([a for _, a, _ in samples])
    f = np.concatenate([b for _, _, b in samples])
    neighbours = cKDTree(m).query(m, k=12)[1]
    delta = f - m
    error = np.linalg.norm(delta - np.median(delta[neighbours],axis=1),axis=1)
    ok = error < .002
    return m[ok], f[ok]


def controls(points, grid):
    cells = np.rint(points / grid).astype(np.int64)
    score = np.linalg.norm(points / grid - cells, axis=1)
    order = np.argsort(score, kind="stable")
    code = cells[:,0] + cells[:,1]*10000 + cells[:,2]*100000000
    return order[np.unique(code[order],return_index=True)[1]]


def evaluate(model, points):
    """Exact r² log(r) interpolation and first derivatives, batched.

    The derivative of the radial basis with respect to x is
    (log(r²) + 1) (x - center). Using it avoids four full spline evaluations.
    SciPy 1.17.1 coefficients use polynomial coordinates (x - shift)/scale.
    """
    ctrl = model.y
    coef = model._coeffs
    weights = coef[:len(ctrl)]
    axes = coef[-3:] / model._scale[:,None]
    base = coef[-4] - model._shift @ axes
    q = np.empty_like(points)
    j = np.empty((len(points),3,3),dtype=float)
    for i in range(0,len(points),512):
        p = points[i:i+512]
        r2 = cdist(p,ctrl,"sqeuclidean")
        log = np.log(np.maximum(r2,1e-25))
        q[i:i+512] = base + p @ axes + (r2 * log) @ (.5*weights)
        log += 1.
        v = log @ weights
        for k in range(3):
            j[i:i+512,k] = axes[k] + p[:,k,None] * v - log @ (ctrl[:,k,None]*weights)
    assert np.allclose(q[::123],model(points[::123]),atol=1e-9)
    h = np.eye(3)*1.e-6
    sample = points[::365]
    centered = np.stack([(model(sample+d)-model(sample-d))/2.e-6 for d in h],axis=1)
    assert np.allclose(j[::365],centered,atol=1e-4)
    return q,j


def remap(male, raw):
    m,f = pairs(raw)
    x,y,z = m.T
    regions = [
        ("head", HEAD, y>1.486, .015, .000015),
        ("thorax", REMAP, (y>.779)&(y<1.605)&(abs(x)<.285), .026, .0001),
        ("leg", LEGS, (y<.976)&(abs(x)<.183), .026, .000015),
    ]
    female = {}
    metrics = {}
    for name, keys, mask, grid, smoothing in regions:
        keys = sorted(keys)
        p = np.concatenate([male[key].p for key in keys])
        ends = np.cumsum([len(male[key].p) for key in keys])
        src, dst = m[mask],f[mask]
        ids = controls(src,grid)
        model = RBFInterpolator(src[ids],dst[ids],kernel="thin_plate_spline",
                                smoothing=smoothing)
        print(name, len(p),"vertices,",len(ids),"controls",flush=True)
        q,j = evaluate(model,p)
        inverted = int(np.sum(np.linalg.det(j)<=0))
        print("  nonpositive before regularisation",inverted,flush=True)
        sigma = .014
        centers, grads, shift = regularise(p,j,sigma=sigma,goal=.115,max_steps=500)
        q += shift
        # Keep out-of-fit comparison samples within 8 mm of a re-fitted mesh.
        # The strided subset avoids overrepresenting the dense original meshes.
        candidate = np.ones(len(src),dtype=bool)
        candidate[ids] = False
        idx = np.where(candidate)[0][::8]
        idx = idx[cKDTree(p).query(src[idx])[0] < .008]
        val = model(src[idx])
        for center, grad in zip(centers,grads):
            d = src[idx] - center
            r2 = (d*d).sum(1) / sigma**2
            local = r2 < 25
            val[local] += np.exp(-.5*r2[local,None]) * (d[local] @ grad)
        residual = np.linalg.norm(val-dst[idx], axis=1)*1000
        det = np.linalg.det(j)
        stats = {
            "vertices":len(p), "controls":len(ids), "testVertices":len(idx),
            "errorMmP50P95Max":np.percentile(residual,[50,95,100]).round(4).tolist(),
            "initialInverted":inverted, "corrections":len(centers),
            "maxCorrectionMm":float(np.linalg.norm(shift,axis=1).max()*1000),
            "minDeterminant":float(det.min()),"maxDeterminant":float(det.max()),
        }
        metrics[name] = stats
        print(" ",stats,flush=True)
        assert np.all(det > 0) and np.isfinite(q).all()
        for key,points in zip(keys,np.split(q,ends[:-1])):
            female[key] = Geometry(points, male[key].f)
    cord = male["spinal_cord"]
    female["spinal_cord"] = Geometry(nerve_warp(cord.p),cord.f)
    return female,metrics

