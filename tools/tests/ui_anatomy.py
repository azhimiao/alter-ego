"""Headless anatomical workflow in a synthetic directory. See browser-tests.md."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import struct

from playwright.sync_api import expect

from ui_roundtrip import ROOT, rig


def check_glb(path: Path):
    data = path.read_bytes()
    magic, version, size, length, tag = struct.unpack_from("<4s4I", data)
    assert (magic, version, size, tag) == (b"glTF", 2, len(data), 0x4E4F534A)
    model = json.loads(data[20:20 + length])
    assert len(model["meshes"]) == 1
    assert len(model["skins"][0]["joints"]) == 47
    primitive = model["meshes"][0]["primitives"][0]
    assert {"JOINTS_0", "WEIGHTS_0"} <= primitive["attributes"].keys()
    assert primitive["targets"]
    position = model["accessors"][primitive["attributes"]["POSITION"]]
    assert abs(position["max"][1] - 1.83) < 0.005
    assert "images" not in model
    print("One skinned surface, 47 joints, morph, scale OK", flush=True)


def check_atlas(q, name):
    p = q.page
    q.click("复位视角")
    p.wait_for_timeout(1500)
    for label, offset in (("center", 0), ("near", -0.008)):
        box = p.locator(".stageWrap canvas").bounding_box()
        p.mouse.click(box["x"] + box["width"] * (0.5 + offset), box["y"] + box["height"] * 0.419)
        expect(p.locator(".structurePanel h2").first).to_have_text("下腹部", timeout=15000)
        q.snap(f"{name}-{label}-abdomen", 1000)
        q.click("返回全身")
        p.wait_for_timeout(1300)
    q.click("神经通路")
    q.snap(name + "-neural", 1100)
    q.click("打开解剖图谱")
    for term in ("右坐骨神经", "左坐骨神经", "右正中神经", "左交感干（颈胸段）", "左迷走神经干", "左杏仁体"):
        q.aria("搜索结构").fill(term)
        p.locator(".catalogList button").filter(has=p.get_by_text(term, exact=True)).first.click()
        expect(p.locator(".structurePanel h2").first).to_have_text(term)
        if term == "左坐骨神经":
            expect(p.locator(".teachingMirror")).to_be_visible()
        q.snap(name + "-" + term, 1100)
        q.click("单独显示")
        q.snap(name + "-" + term + "-solo", 1100)
        q.click("恢复周围结构")
    q.click("返回全身")
    p.wait_for_timeout(950)
    print(name, "abdomen and six neural targets OK", flush=True)


def run(q):
    p = q.page
    q.snap("lobby", 1200)
    q.click("上身特写")
    q.click("抬手")
    q.snap("portrait", 2300)
    q.click("自然")
    q.click("全身视角")
    check_atlas(q, "female")
    q.click("照片建模与分身外观")
    for prefix, label in (("front", "正面全身照"), ("side", "侧面全身照")):
        q.aria(label).set_input_files(ROOT / "tools/scan" / f"sample-{prefix}.png")
    p.get_by_role("checkbox", name=re.compile("我同意")).check()
    q.click("提取轮廓")
    q.btn("应用到分身").wait_for(timeout=40000)
    q.snap("photo")
    q.click("应用到分身")
    q.click("男性参考")
    p.get_by_role("spinbutton").fill("183")
    p.wait_for_timeout(2000)
    p.locator(".bodyScene[data-ready=yes]").wait_for(timeout=30000)
    with p.expect_download(timeout=20000) as download:
        q.click("导出当前着装外形 · GLB")
    path = q.path / "fitted-183.glb"
    download.value.save_as(path)
    check_glb(path)
    q.click("保存外观")
    p.locator("dialog").wait_for(state="hidden")
    p.reload()
    p.locator(".bodyScene[data-ready=yes]").wait_for(timeout=75000)
    q.click("照片建模与分身外观")
    expect(q.btn("男性参考")).to_have_attribute("aria-pressed", "true")
    expect(p.get_by_text("已使用照片比例", exact=True)).to_be_visible()
    q.click("关闭窗口")
    check_atlas(q, "male")
    p.set_viewport_size({"width": 390, "height": 844})
    q.click("更多")
    q.click("身心回路")
    q.click("收起")
    q.click("探索")
    q.click("打开解剖目录")
    q.aria("搜索结构").fill("左杏仁核")
    p.locator(".catalogList button").first.click()
    q.aria("左杏仁体 · 结构详情").wait_for()
    q.snap("phone-target", 1250)
    expect(p.locator("aside.structurePanel")).to_have_count(0)
    p.locator(".mobileReveal").click()
    expect(p.locator(".structurePanel h2").first).to_have_text("左杏仁体")
    q.click("单独显示")
    expect(p.locator("aside.structurePanel")).to_have_count(0)
    q.snap("phone-isolated", 1250)
    print("Mobile anatomy OK", flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Use an interpreter without -O for assertions.")
    parser = argparse.ArgumentParser()
    parser.add_argument("--chromium", type=Path)
    parser.add_argument("--artifacts", type=Path)
    args = parser.parse_args()
    with rig("atlas", gl=True, **vars(args)) as session:
        run(session)
    with rig("fallback", gl=False, **vars(args)) as session:
        session.page.locator(".bodyScene[data-ready=static]").wait_for(timeout=30000)
        session.snap("static", 650)
        session.click("神经通路")
        session.snap("static-neural", 650)
    print("Anatomy and fallback checks passed")
