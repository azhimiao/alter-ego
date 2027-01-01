"""Numerical audit of the decoded atlas, registry and both breath endpoints.

The quality gates compare supplied geometries only. They do not establish
diagnostic accuracy, watertightness of every upstream component, or absence
of intersections under arbitrary clipping or deformation.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from scipy.spatial import cKDTree
import trimesh

from breath import displacement
from modelio import Geometry, read, SEXES, HEIGHT

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
sys.path.insert(0,str(HERE.parent/"nerves"))
from audit_geometry import axis_hits


def derived(path,sex):
    mesh = read(path)
    n = len(mesh.p)
    with path.open("rb") as fp:
        fp.seek(8+24*n+12*len(mesh.f))
        motion = np.fromfile(fp,dtype="<f4",count=3*n).reshape(-1,3)
    if not np.allclose(motion,displacement(mesh.p,sex),atol=2.e-6,rtol=0):
        raise ValueError("Inconsistent morph in "+path.name)
    return mesh,motion


def bilateral(rows,parts,sex):
    entries = {row["key"]:row for row in rows if row[sex]}
    asymmetry = {}
    for key,row in entries.items():
        if not key.endswith("_l"):
            continue
        right = entries[key[:-1]+"r"]
        reflected = np.asarray(right[sex])*[-1,1,1]
        asymmetry[key[:-2]]=np.linalg.norm(row[sex]-reflected)*1000
        if row["system"]=="joints":
            if asymmetry[key[:-2]] > 16:
                raise ValueError("Check paired landmark placement for "+key)
        else:
            for k,sign in ((key,+1),(right["key"],-1)):
                assert sign * np.median(parts[k][0].p[:,0]) > 0, k
    distances = []
    for key,row in entries.items():
        if row["system"] != "joints":
            continue
        nearest = [cKDTree(parts[k][0].p).query(row[sex])[0]*1000 for k in row["meshes"]]
        if min(nearest)>22 or max(nearest)>35:
            raise ValueError(f"Review {sex} {key} and its adjoining bones: {nearest}")
        distances.extend(nearest)
    print(sex, len(asymmetry),"pairs, joint to bone nearest sampled vertex (mm)",
          np.round([min(distances),max(distances)],3),"mirrored joint differences (mm)",
          {k:round(float(v),2) for k,v in asymmetry.items()
           if entries[k+"_l"]["system"]=="joints"})


def shape(parts,sex):
    for key,count in (("lung_l",2),("lung_r",3),("spinal_cord",1),("skin",3)):
        mesh,motion = parts[key]
        assert np.bincount(mesh.components()).size == count,(sex,key)
        for weight in (0.,1.):
            p = mesh.p + weight*motion
            item = trimesh.Trimesh(p,mesh.f,process=False)
            assert item.volume>0 and np.isfinite(item.volume), (sex,key)
            if key=="skin":
                assert item.is_watertight and item.is_winding_consistent,sex
                assert abs(p[:,1].min()) < .000003
                assert abs(p[:,1].max()-HEIGHT[sex]) < .000003
            if key=="spinal_cord":
                assert .31 < np.ptp(p[:,1]) < .48
    for key in ("lung_l","lung_r","heart","diaphragm","skin","trapezius_l","trapezius_r"):
        measure = np.linalg.norm(parts[key][1],axis=1)
        assert .00025 < max(measure) < .020,(sex,key)
    for key in ("brain","hand_l","foot_l","hippocampus_r"):
        assert not np.any(parts[key][1]), (sex,key)


def check_crossings(parts,sex,weight):
    cover,motion = parts["skin"]
    c = cover.components()
    largest = np.bincount(c).argmax()
    tri = (cover.p+weight*motion)[cover.f[c[cover.f[:,0]]==largest]]
    names = sorted(set(parts)-{"skin"})
    points = np.vstack([parts[k][0].p+weight*parts[k][1] for k in names])
    hits = np.column_stack([axis_hits(points,tri,axis) for axis in range(3)])
    even = (hits%2==0).sum(1)>=4
    visible = even & np.any(hits==0,axis=1)
    # Eye wells and the open mouth lead into intentional cavities.
    below = points[:,1] < (1.474 if sex=="male" else 1.383)
    unexpected = visible & below
    print(sex,"breath",weight,"sampled",len(points),"candidate aperture points",
          int(visible.sum()),"below neckline",int(unexpected.sum()),flush=True)
    if unexpected.any():
        labels = np.concatenate([np.repeat(k,len(parts[k][0].p)) for k in names])
        print(dict(zip(*np.unique(labels[unexpected],return_counts=True))))
        raise ValueError("Review superficial structures and garment clearance")


def audit(models,schema,full):
    rows = json.loads((schema/"anatomy.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="atlas-audit-") as stage:
        subprocess.run(["node",str(HERE/"verify.cjs"),str(PROJECT),stage,
                        str(models.resolve()),str(schema.resolve())],check=True)
        for sex in SEXES:
            parts = {f.stem:derived(f,sex) for f in (Path(stage)/sex).glob("*.bin")}
            bilateral(rows,parts,sex)
            shape(parts,sex)
            if full:
                for strength in (0.,1.):
                    check_crossings(parts,sex,strength)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--models",type=Path,default=PROJECT/"apps/web/public/models")
    cli.add_argument("--schema",type=Path,default=PROJECT/"packages/shared-schema")
    cli.add_argument("--full",action="store_true",help="Run six-direction shell checks too")
    options=cli.parse_args()
    audit(options.models,options.schema,options.full)

