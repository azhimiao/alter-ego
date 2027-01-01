"""Author the two educational atlases from pinned, attributed source material."""
from __future__ import annotations
import argparse
import json
from pathlib import Path

import numpy as np

from breath import displacement
from catalog import catalog, dump
from contain import calibrate
from fetch import verify
from finish import finish
from modelio import Geometry, SEXES, combine, read, read_bp
from plan import OBJECTS, budget
from optimizer import decimate
from parenchyma import LOBES, restore_lobes
from registration import remap
from sculpt import clean_mask
from shell import build as coverall

HERE = Path(__file__).resolve().parent


def clean(g):
    """Cull zero-area and repeated triangles. Keep source orientation."""
    a,b,c = g.p[g.f].transpose(1,0,2)
    keep = np.linalg.norm(np.cross(b-a,c-a),axis=1) > 1.e-14
    # Collapsed, coincident opposite faces cancel in pairs. Keeping just one
    # of two inverse triangles creates artificial open edges at the seam.
    _,ids,counts = np.unique(np.sort(g.f,axis=1),axis=0,
                             return_index=True,return_counts=True)
    return g.subset(ids[keep[ids] & (counts%2==1)])


def imported(key,path):
    g = read(path).weld()
    if key.startswith(("arteries_leg_", "veins_leg_")) and path.parent.name == "male":
        # Remove medial perineal branches mistakenly classified as leg vessels.
        labels = g.components()
        ids = np.arange(1+labels.max())
        max_x = np.zeros(len(ids))
        min_y = np.full(len(ids),2.)
        np.maximum.at(max_x, labels, abs(g.p[:,0]))
        np.minimum.at(min_y, labels, g.p[:,1])
        drop = (max_x < .034) & (min_y > .765)
        g = g.subset(~drop[labels[g.f[:,0]]])
    if key == "larynx":
        # The upstream group also carries bilateral costal cartilages.
        # There is a component-free gap between y=1.399 m and 1.465 m.
        assert np.all(np.ptp((g.p[g.f,1] > 1.425).astype("i1"),axis=1)==0)
        g = g.subset(g.p[g.f[:,0],1] > 1.425)
    return clean(decimate(g,budget(key,len(g.f))))


def source(key,folder):
    geometries = [read_bp(folder/("FJ"+str(i)+".obj")) for i in OBJECTS[key]]
    count = np.array([len(g.f) for g in geometries])
    cap = budget(key,count.sum())
    if key in LOBES:
        return clean(restore_lobes(key,dict(zip(OBJECTS[key],geometries)),cap))
    if count.sum() <= cap:
        return clean(combine(geometries))
    # Source components have very different sizes. Preserve small parts rather
    # than collapsing them when a larger enclosing group is simplified.
    floor = np.minimum(count,max(30,min(200,int(cap/len(count)*.32))))
    extra = count - floor
    quotas = floor + np.rint(extra * ((cap-floor.sum()) / extra.sum())).astype(int)
    if key == "brain":
        # Avoid sacrificing the lower-resolution frontal and central gyri
        # because of dense triangulation of the orbital surface.
        quotas = np.minimum(count, np.round(quotas*.62 + np.minimum(count,1200)*.47))
        return clean(combine([decimate(g,n).interpolate(2,.16)
                              for g,n in zip(geometries,quotas)]))
    mesh = clean(combine([decimate(g,n) for g,n in zip(geometries,quotas)]))
    if key == "spinal_cord":
        # Two microscopic fragments at the caudal end are isolated after
        # cancellation of opposite coincident faces. Keep the continuous cord.
        labels = mesh.components()
        sizes = np.bincount(labels)
        assert sizes.sum()-sizes.max() < 20
        mesh = mesh.subset(labels[mesh.f[:,0]]==sizes.argmax())
    return mesh


def bodies(raw,folder):
    male = {}
    for f in sorted((raw/"male").glob("*.bin")):
        if f.stem in OBJECTS or f.stem == "skin":
            continue
        male[f.stem] = imported(f.stem,f)
    for key in OBJECTS:
        male[key] = source(key,folder)
        print(" ",key, len(male[key].f),flush=True)
    female,stats = remap(male,raw)
    for f in sorted((raw/"female").glob("*.bin")):
        if f.stem in female or f.stem=="skin":
            continue
        female[f.stem] = imported(f.stem,f)
    # Upstream mammary tissue labels are distinct, but their transformed
    # centroids are both to the anatomical right. Translate the left mesh
    # laterally without reflecting its anatomy or altering its handedness.
    left,right = female["breast_l"],female["breast_r"]
    shift = -(right.p[:,0].mean()+left.p[:,0].mean())
    if shift > .05 and left.p[:,0].mean()<0:
        left.p[:,0] += shift
    for tissue in (left,right):
        tissue.p[:,2] -= .004
    return {"male":male,"female":female},stats


def save(g,sex,key,out):
    assert np.isfinite(g.p).all() and len(g.p)>3, (sex,key)
    assert 0 <= g.f.min() <= g.f.max() < len(g.p)
    delta = displacement(g.p,sex)
    # Use fixed mantissa steps for the small relative morph, not the atlas.
    delta = np.rint(delta * 262144.) / 262144.
    g.write(out/sex/(key+".bin"),delta)


def shell(raw,folder,sex,parts,cache=None):
    face = read(raw/"female"/"skin.bin")
    if cache is not None and cache.exists():
        base = read(cache)
    else:
        base = coverall(read_bp(folder/"FJ2810.obj") if sex=="male" else face,sex,parts=parts)
        if cache is not None:
            base.write(cache)
            base = read(cache)
    return finish(clean_mask(base,face,sex),sex)


def generate(raw,folder,src,out,registry,cache=None):
    verify(folder)
    bodies_by_sex,stats = bodies(raw,folder)
    out.mkdir(exist_ok=True,parents=True)
    for sex,meshes in bodies_by_sex.items():
        cover,colors = shell(raw,folder,sex,meshes,cache/(sex+"_shell.bin") if cache else None)
        stats[sex+"Contact"] = calibrate(meshes,sex,cover)
        for key,g in meshes.items():
            save(g,sex,key,out)
        save(cover,sex,"skin",out)
        colors.tofile(out/sex/"skin.rgb")
    (out/"registration.json").write_text(json.dumps(stats,indent=2),encoding="utf-8")
    rows,locations = catalog(out,src)
    registry.mkdir(exist_ok=True,parents=True)
    dump(registry/"anatomy.json",rows)
    dump(registry/"anchors.json",locations)
    print(len(rows),"structures,",len(locations),"location targets")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("raw", type=Path, help="Output folder from decode.mjs")
    parser.add_argument("objects", type=Path, help="Verified BodyParts3D 4.3 OBJ directory")
    parser.add_argument("source", type=Path, help="open-anatomy-3d 0.1.0 folder")
    parser.add_argument("out", type=Path, help="Output folder for intermediate meshes")
    parser.add_argument("registry", type=Path, help="Directory for the two JSON indexes")
    parser.add_argument("--cache", type=Path, help="Optional persistent cache for the suit")
    args = parser.parse_args()
    generate(args.raw,args.objects,args.source,args.out,args.registry,args.cache)
