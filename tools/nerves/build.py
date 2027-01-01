"""Build the peripheral-nerve extension offline. See docs/神经模型校准.md."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

import numpy as np
from scipy.interpolate import RBFInterpolator

from registry import EXCLUDED, KEEP_LARGEST, select

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "anatomy"))
from breath import displacement
from modelio import Geometry, combine


def read_obj(raw):
    """Weld identically positioned OBJ vertices split for source shading."""
    lines = raw.decode("utf-8").splitlines()
    positions = np.fromstring(
        " ".join(s[2:] for s in lines if s.startswith("v ")), sep=" "
    ).reshape(-1, 3)
    pos = (positions[:, [0, 2, 1]] * [1, 1, -1] + [.647, 78.1112, -100.7677]) * .001
    faces = np.array([[int(v.split("/")[0]) - 1 for v in s.split()[1:]]
                      for s in lines if s.startswith("f ")], dtype=np.int32)
    if faces.ndim != 2 or faces.shape[1] != 3 or faces.min() < 0 or faces.max() >= len(pos):
        raise ValueError("Invalid OBJ indices")
    xyz, index = np.unique(pos, axis=0, return_inverse=True)
    return Geometry(xyz, index[faces].astype(np.int32))


def load_objects():
    """Never guess the anatomical identity of a component from its location."""
    manifest = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
    objects = {}
    with zipfile.ZipFile(HERE / "bodyparts3d-4.3.zip") as archive:
        for code, metadata in manifest["objects"].items():
            raw = archive.read(code + ".obj")
            if hashlib.sha256(raw).hexdigest() != metadata["sha256"]:
                raise ValueError(f"{code} source digest mismatch")
            for line in ("Compatibility version : 4.3", "File ID : " + code,
                         "Concept ID : " + metadata["fma"], "English name : " + metadata["name"]):
                if line.encode("utf-8") not in raw[:1200]:
                    raise ValueError(f"{code} header mismatch")
            objects[int(code[2:])] = read_obj(raw)
    return objects, manifest


def clean(obj, number):
    if number not in KEEP_LARGEST:
        return obj
    parts = obj.components()
    keep = int(np.bincount(parts).argmax())
    return obj.subset(parts[obj.f[:, 0]] == keep)


def warp(points):
    """Matched-body fit, then smooth local regularisation of the deformation."""
    with np.load(HERE / "warp.npz") as fit:
        transform = RBFInterpolator(
            fit["control_m"], fit["control_f"], kernel="thin_plate_spline",
            smoothing=float(fit["smoothing"])
        )
    result = transform(points)
    with np.load(HERE / "correction.npz") as corr:
        sigma = float(corr["sigma"])
        for center, gradient in zip(corr["centers"], corr["gradients"]):
            d = points - center
            r2 = (d * d).sum(axis=1) / sigma ** 2
            local = r2 < 25
            result[local] += np.exp(-.5 * r2[local, None]) * (d[local] @ gradient)
    return result


def fit_cover(points, source_ids, sex):
    """Fit exposed superficial tips to the training shell without adding any segments."""
    result = points.copy()
    fields = json.loads((HERE / "cover.json").read_text(encoding="utf-8"))
    for code, controls in fields[sex].items():
        mask = np.isin(source_ids, [int(i) for i in code.split(",")])
        base = points[mask]
        derivative = np.tile(np.eye(3), (len(base), 1, 1))
        for center, shift, sigma in controls:
            d = base - center
            weight = np.exp(-.5 * (d * d).sum(axis=1) / sigma**2)
            result[mask] += weight[:, None] * shift
            derivative -= weight[:, None, None] * np.einsum("ij,k->ijk", d, shift) / sigma**2
        if np.linalg.det(derivative).min() <= 0:
            raise ValueError(f"{code} cover fit orientation changed")
    if np.linalg.norm(result - points, axis=1).max() > .004:
        raise ValueError("Review excessive terminal displacement")
    return result


def validate(mesh, name):
    f, p = mesh.f, mesh.p
    if not np.isfinite(p).all() or len(p) >= 65535:
        raise ValueError(f"{name} position error")
    edge = f[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2)
    _, counts = np.unique(np.sort(edge, axis=1), axis=0, return_counts=True)
    directed = np.unique(edge, axis=0)
    if (counts != 2).any() or len(directed) != len(edge):
        raise ValueError(f"{name} open or inconsistently wound surface")
    a, b, c = p[f].transpose(1, 0, 2)
    areas = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    if np.any(areas <= 1.e-16) or mesh.signed_volume() <= 0:
        raise ValueError(f"{name} collapsed or inverted surface")


def choose_anchor(item, male, female):
    """Pick one actual surface vertex, including on curved and branched structures."""
    sign = 1 if item.side == "left" else -1
    candidates = (male[:, 0] * sign > 0) & (female[:, 0] * sign > 0)
    if item.level is not None:
        candidates &= np.abs(male[:, 1] - item.level) < .006
    choices = np.flatnonzero(candidates)
    if not len(choices):
        raise ValueError(f"{item.key} has no valid anchor on its stated side")
    mid = np.median(male[choices], axis=0)
    if item.level is not None:
        mid[1] = item.level
    i = choices[np.linalg.norm(male[choices] - mid, axis=1).argmin()]
    radius = max(float(np.linalg.norm(p - p[i], axis=1).max()) for p in (male, female))
    return male[i].round(7).tolist(), female[i].round(7).tolist(), round(max(.012, radius), 5)


def build(temp, out):
    entries = select()
    objects, manifest = load_objects()
    ids = [n for row in entries for n in row.ids] + sum(EXCLUDED.values(), [])
    if len(ids) != len(set(ids)) or set(ids) != objects.keys():
        raise ValueError("Unexpected source coverage")
    parts = {n: clean(objects[n], n) for row in entries for n in row.ids}
    meshes = [combine([parts[n] for n in row.ids]) for row in entries]
    source_ids = np.concatenate([np.repeat(n, len(part.p)) for n, part in parts.items()])
    source = np.concatenate([mesh.p for mesh in meshes])
    male = fit_cover(source, source_ids, "male")
    female = fit_cover(warp(source), source_ids, "female")
    rows, sources, offset = [], {}, 0
    for item, mesh in zip(entries, meshes):
        stop = offset + len(mesh.p)
        pair = {"male": male[offset:stop], "female": female[offset:stop]}
        for sex, points in pair.items():
            # Validate the actual float32 export, at both ends of the shared morph.
            xyz = points.astype("<f4").astype(np.float64)
            obj = Geometry(xyz, mesh.f)
            delta = displacement(xyz, sex).astype("<f4")
            validate(obj, item.key)
            validate(Geometry(xyz + delta, mesh.f), item.key + " inhale")
            obj.write(temp / sex / (item.key + ".bin"), delta)
        m, f, radius = choose_anchor(item, pair["male"], pair["female"])
        rows.append(dict(key=item.key, label=item.label, en=item.english, latin=item.latin,
                         system="nerves", layer="neural", meshes=[item.key], side=item.side,
                         view=item.view, male=m, female=f, radius=radius,
                         aliases=list(item.aliases)))
        sources[item.key] = [
            dict(obj=f"FJ{n}", fma=manifest["objects"][f"FJ{n}"]["fma"],
                 selection="largest" if n in KEEP_LARGEST else "all")
            for n in item.ids
        ]
        offset = stop
    catalog = out / "packages" / "shared-schema"
    catalog.mkdir(parents=True, exist_ok=True)
    if (catalog / "anatomy.json").is_file():
        primary = json.loads((catalog / "anatomy.json").read_text(encoding="utf-8"))
        collisions = set(sources).intersection(x["key"] for x in primary)
        if collisions:
            raise ValueError(f"Keys also in the primary atlas: {collisions}")
    (temp / "metadata.json").write_text(json.dumps(sources), encoding="utf-8")
    (temp / "nerves.json").write_text(
        json.dumps(rows, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8"
    )
    model_dir = out / "apps" / "web" / "public" / "models"
    model_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(["node", str(HERE / "pack.cjs"), str(temp)], check=True)
    for sex in ("male", "female"):
        filename = f"nerves-{sex}.glb"
        (model_dir / filename).write_bytes((temp / filename).read_bytes())
    (catalog / "nerves.json").write_bytes((temp / "nerves.json").read_bytes())
    print(len(entries), "structures,", len(male), "vertices,",
          sum(len(m.f) for m in meshes), "triangles per model")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="nerve-atlas-") as tmp:
        build(Path(tmp), args.out.resolve())
