"""Offline atlas export. See docs/神经图谱补充.md for sources and limitations."""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import numpy as np

# isort: split
# Bootstrap this project’s sibling geometry helpers before importing them.
from atlas import HERE, ROOT, curves, entries

# isort: split
from breath import displacement
from build import choose_anchor, validate
from modelio import SEXES, Geometry
from sweep import objects


def call(*args):
    subprocess.run(["node", *map(str, args)], check=True)


def render(paths, mapped, temp, dest):
    rows = entries()
    meshes = {}
    for sex in SEXES:
        meshes[sex], widths = objects(paths, rows, mapped[sex])
        print(
            sex,
            "width limits",
            np.sum(widths < paths.radii),
            "of",
            len(widths),
            "smallest ratio",
            round(float((widths / paths.radii).min()), 4),
        )
        for key, obj in meshes[sex].items():
            obj.p = obj.p.astype("<f4").astype(float)
            morph = displacement(obj.p, sex).astype("<f4")
            validate(obj, key)
            validate(Geometry(obj.p + morph, obj.f), key + " inhale")
            obj.write(temp / sex / (key + ".bin"), morph)
    catalog = []
    sources = {}
    for item in rows:
        sign = "左侧" if item.side == "left" else "右侧"
        aliases = [
            sign + item.label[1:],
            item.side + "_" + item.key[:-2],
            *item.aliases,
        ]
        en = item.side.title() + " " + item.source[:-2].lower()
        m, f, radius = choose_anchor(
            SimpleNamespace(side=item.side, level=None, key=item.key),
            meshes["male"][item.key].p,
            meshes["female"][item.key].p,
        )
        fields = {
            "key": item.key,
            "label": item.label,
            "en": en,
            "latin": item.latin,
            "system": "nerves",
            "layer": "neural",
            "meshes": [item.key],
            "side": item.side,
            "view": item.view,
            "male": m,
            "female": f,
            "radius": radius,
            "aliases": aliases,
        }
        if item.side == "left":
            fields["mirrored"] = True
        catalog.append(fields)
        selected = [
            int(k.split("#")[1])
            for k in paths.records
            if k.startswith(item.source + "#")
        ]
        sources[item.key] = [
            {
                "obj": item.source,
                "bezierSplines": selected,
                "mirrored": item.side == "left",
            }
        ]
    (temp / "metadata.json").write_text(json.dumps(sources), encoding="utf-8")
    (temp / "extensions.json").write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    call(HERE / "pack.cjs", temp)
    preview = temp / "staged"
    for base in [preview, dest]:
        model = base / "apps/web/public/models"
        schema = base / "packages/shared-schema"
        model.mkdir(parents=True, exist_ok=True)
        schema.mkdir(parents=True, exist_ok=True)
        for sex in SEXES:
            name = f"extensions-{sex}.glb"
            (model / name).write_bytes((temp / name).read_bytes())
        (schema / "extensions.json").write_bytes(
            (temp / "extensions.json").read_bytes()
        )
        if base == preview:
            call(HERE / "verify.cjs", preview)


def build(dest):
    paths = curves()
    with np.load(HERE / "fit.npz", allow_pickle=False) as fit:
        if list(paths.records) != fit["paths"].tolist():
            raise ValueError("Source selection changed. Run refit.py.")
        if not (
            np.allclose(fit["source"], paths.points, rtol=0, atol=1e-12)
            and np.allclose(fit["radii"], paths.radii, rtol=0, atol=1e-12)
        ):
            raise ValueError("Source geometry changed. Run refit.py.")
        mapped = {sex: fit[sex] for sex in SEXES}
    with TemporaryDirectory(prefix="neuroatlas-") as folder:
        render(paths, mapped, Path(folder), dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT)
    build(parser.parse_args().out.resolve())
