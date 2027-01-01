"""Clothed synthetic fixtures exercise real ONNX inference and HTTP round trips."""

from __future__ import annotations

import base64
from io import BytesIO

import numpy as np
import pytest
from app import scan
from app.common import ROOT
from app.main import app_factory
from fastapi.testclient import TestClient
from PIL import Image, ImageOps

DATA = ROOT / "tools" / "scan"
FRONT = (DATA / "sample-front.png").read_bytes()
SIDE = (DATA / "sample-side.png").read_bytes()


def _image(data=FRONT):
    with Image.open(BytesIO(data)) as src:
        return src.convert("RGB")


def _encode(image, fmt="PNG", **options):
    stream = BytesIO()
    image.save(stream, fmt, **options)
    return stream.getvalue()


def _column(result, key):
    return np.asarray([r[key] for r in result["sections"]])


@pytest.fixture(scope="module")
def both():
    return scan.fit_photos(FRONT, SIDE)


def test_physical_model_runs_on_cpu_and_known_contours(both):
    assert scan._session().get_providers() == ["CPUExecutionProvider"]
    assert set(both) == {"sections", "warnings", "front", "side"}
    assert _column(both, "level").tolist() == [0.94, 0.82, 0.73, 0.62, 0.53, 0.42, 0.20]
    # Expected spans read from the known vector geometry, in units of its
    # 855-pixel height. Chest and profile sleeves intentionally overlap.
    assert _column(both, "width") == pytest.approx(
        np.array([87, 198, 153, 154, 180, 79, 54]) / 855, abs=0.014
    )
    assert _column(both, "depth") == pytest.approx(
        np.array([95, 110, 123, 108, 116, 97, 68]) / 855, abs=0.018
    )
    assert any("遮挡" in v for v in both["warnings"])


@pytest.mark.parametrize("key", ["front", "side"])
def test_preview_has_only_flat_contour_and_empty_surrounding_area(both, key):
    prefix, encoded = both[key].split(",", 1)
    assert prefix == "data:image/png;base64"
    with Image.open(BytesIO(base64.b64decode(encoded, validate=True))) as image:
        assert image.size == (240, 276)
        assert image.mode == "RGBA"
        assert not image.info
        pixels = np.asarray(image)
        assert pixels[:, :, 3].min() == 0 and pixels[:, :, 3].max() == 255
        assert not pixels[:7, :, 3].any()
        visible = pixels[pixels[:, :, 3] > 0]
        assert len(np.unique(visible[:, :3], axis=0)) == 1


def test_frontal_alone_does_not_fill_in_a_profile(both):
    single = scan.fit_photos(FRONT)
    assert single["side"] is None
    assert all(s["depth"] is None for s in single["sections"])
    assert _column(single, "width").tolist() == _column(both, "width").tolist()
    assert any("厚度" in x for x in single["warnings"])


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
def test_reencoding_is_stable(fmt, both):
    result = scan.fit_photos(_encode(_image(), fmt), _encode(_image(SIDE), fmt))
    for name in ("width", "depth"):
        assert _column(result, name) == pytest.approx(_column(both, name), abs=0.009)


def test_exif_orientation_applied_before_stature_checks_and_dropped(both):
    exif = Image.Exif()
    exif[274] = 6
    exif[270] = "do not retain this description"
    landscape = _image().transpose(Image.Transpose.ROTATE_90)
    result = scan.fit_photos(_encode(landscape, "JPEG", exif=exif))
    assert _column(result, "width") == pytest.approx(_column(both, "width"), abs=0.009)
    with Image.open(BytesIO(base64.b64decode(result["front"].split(",")[1]))) as check:
        assert not check.getexif()
        assert not check.info


def test_mirrored_projections_preserve_spans(both):
    result = scan.fit_photos(
        _encode(ImageOps.mirror(_image())), _encode(ImageOps.mirror(_image(SIDE)))
    )
    for name in ("width", "depth"):
        assert _column(result, name) == pytest.approx(_column(both, name), abs=0.01)


@pytest.mark.parametrize("factor", [0.86, 1.16])
def test_changed_photo_width_changes_all_seven_sections(factor, both):
    size = (round(600 * factor), 1000)
    result = scan.fit_photos(_encode(_image().resize(size)), SIDE)
    assert _column(result, "width") == pytest.approx(_column(both, "width") * factor, abs=0.01)
    assert _column(result, "depth") == pytest.approx(_column(both, "depth"), abs=0.001)


def test_changed_profile_changes_depth_while_width_stays_fixed(both):
    result = scan.fit_photos(FRONT, _encode(_image(SIDE).resize((672, 1000))))
    assert _column(result, "depth") == pytest.approx(_column(both, "depth") * 1.12, abs=0.014)
    assert _column(result, "width") == pytest.approx(_column(both, "width"), abs=0.001)


def test_projection_survives_a_nonuniform_background(both):
    rgb = np.asarray(_image())
    noise = np.random.default_rng(133).normal(0, 18, rgb.shape)
    image = Image.fromarray(np.clip(rgb + noise, 0, 255).astype(np.uint8))
    result = scan.fit_photos(_encode(image))
    assert _column(result, "width") == pytest.approx(_column(both, "width"), abs=0.022)


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"a bitmap",
        FRONT[:90],
        _encode(_image(), "BMP"),
        _encode(_image().resize((128, 480))),
        _encode(_image().resize((240, 440))),
        _encode(Image.new("RGB", (500, 900), "white")),
        _encode(Image.new("RGB", (500, 900), "black")),
        _encode(Image.new("RGBA", (500, 900), (100, 120, 155, 0))),
        _encode(_image().crop((0, 100, 600, 1000))),
        _encode(_image().crop((0, 0, 600, 860))),
        _encode(_image().crop((0, 0, 600, 665))),
        _encode(_image().rotate(22, fillcolor="#edf4f6")),
        _encode(_image().rotate(180, fillcolor="#edf4f6")),
        SIDE,
    ],
)
def test_ambiguous_fronts_have_no_automatic_fallback(data):
    with pytest.raises(ValueError, match="正面照"):
        scan.fit_photos(data)


def test_invalid_side_cannot_silently_create_a_single_view_fit():
    for bad in (FRONT, b"", SIDE[:64]):
        with pytest.raises(ValueError, match="侧面照"):
            scan.fit_photos(FRONT, bad)


def test_rejects_disconnected_second_subject():
    image = _image().crop((90, 0, 510, 1000))
    double = Image.new("RGB", (840, 1000))
    double.paste(image)
    double.paste(image, (420, 0))
    with pytest.raises(ValueError):
        scan.fit_photos(_encode(double))


def test_rejects_pure_noise():
    data = np.random.default_rng(35).integers(0, 256, size=(700, 400, 3), dtype=np.uint8)
    with pytest.raises(ValueError):
        scan.fit_photos(_encode(Image.fromarray(data)))


@pytest.mark.parametrize("area", [(0, 0, 600, 135), (0, 825, 600, 1000), (0, 457, 600, 573)])
def test_uniform_cutouts_are_not_replaced_by_generated_anatomy(area):
    picture = _image()
    picture.paste(picture.getpixel((0, 0)), area)
    with pytest.raises(ValueError):
        scan.fit_photos(_encode(picture))


def test_unsteady_camera_does_not_attach_an_arm_to_chest_section(both):
    picture = _image()
    result = scan.fit_photos(_encode(picture.rotate(4, fillcolor=picture.getpixel((0, 0)))))
    assert abs(result["sections"][2]["width"] - both["sections"][2]["width"]) < 0.02


def test_limits_and_animation():
    with pytest.raises(ValueError, match="20 MiB"):
        scan.fit_photos(b"0" * (20 * 2**20 + 1))
    with pytest.raises(ValueError, match="静态"):
        scan.fit_photos(_encode(_image(), save_all=True, append_images=[_image(SIDE)]))


def test_missing_or_corrupt_model_fails_closed(monkeypatch, tmp_path):
    other = tmp_path / "wrong-model.onnx"
    monkeypatch.setattr(scan, "_PATH", other)
    scan._session.cache_clear()
    for exists in (False, True):
        if exists:
            other.write_bytes(b"x")
        with pytest.raises(ValueError, match="校验失败"):
            scan.fit_photos(FRONT)


def test_roundtrip_preview_keeps_originals_out_of_profiles_and_exports(tmp_path):
    app = app_factory(tmp_path)
    with TestClient(app) as api:
        endpoint = "/api/personal/fit-photos"
        params = {"frontBytes": len(FRONT), "consent": "true"}
        assert api.post(endpoint, params=params, content=FRONT).status_code == 401
        assert api.post("/api/unlock", json={"ticket": app.state.tickets.issue()}).is_success
        before = api.get("/api/personal/state").json()
        assert (
            api.post(endpoint, params={"frontBytes": len(FRONT)}, content=FRONT).status_code == 422
        )
        assert api.post(endpoint, params=params, content=FRONT[:-3]).status_code == 422
        # Re-encoded illustrations, never personal photos.
        f = _encode(_image(), "JPEG")
        s = _encode(_image(SIDE), "JPEG")
        params["frontBytes"] = len(f)
        response = api.post(endpoint, params=params, content=f + s)
        assert response.is_success
        assert response.headers["cache-control"] == "no-store"
        result = response.json()
        assert len(result["sections"]) == 7
        assert api.post("/api/demo/fit-example").is_success
        new = api.get("/api/personal/state").json()
        assert new["revision"] == before["revision"]
        assert new["photos"] == before["photos"] == []
        assert new["shape"] == before["shape"]
        shape = {**new["shape"], "sections": result["sections"]}
        save = api.post(
            "/api/personal/appearance", json={"revision": new["revision"], "shape": shape}
        )
        assert save.is_success
        stored = api.get("/api/personal/state").json()
        assert stored["shape"]["sections"] == result["sections"]
        assert not stored["photos"]
        exported = api.get("/api/personal/export")
        assert exported.is_success
        assert "data:image/" not in exported.text
        assert result["front"] not in exported.text and result["side"] not in exported.text
