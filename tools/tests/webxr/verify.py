"""Exercise real Three.js and the local GLBs in a synthetic WebXR session."""

import argparse
import base64
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
MODELS = ROOT / "apps/web/public/models"
MODULES = ROOT / "node_modules"
ORIGIN = "https://xr.test/"


def compile_scene(output):
    subprocess.run(
        [
            "node",
            str(MODULES / "typescript/bin/tsc"),
            "--target",
            "ES2022",
            "--lib",
            "dom,dom.iterable,esnext",
            "--strict",
            "--moduleResolution",
            "bundler",
            "--module",
            "esnext",
            "--esModuleInterop",
            "--isolatedModules",
            "--resolveJsonModule",
            "--skipLibCheck",
            "--noUnusedLocals",
            "--noUnusedParameters",
            "--rootDir",
            ".",
            "--outDir",
            str(output),
            "apps/web/src/components/scene/immersive.ts",
        ],
        cwd=ROOT,
        check=True,
    )


def verify(browser, output, screenshots):
    errors = []
    broken = set()
    requests = 0

    def serve(route):
        nonlocal requests
        url = route.request.url
        if not url.startswith(ORIGIN):
            errors.append("Unexpected request")
            route.abort()
            return
        path = urlsplit(url).path[1:]
        if path == "favicon.ico":
            route.fulfill(status=204)
            return
        if path in ("", "audit.js", "rays.js"):
            folder, file = HERE, path or "session.html"
        elif path.startswith("three/"):
            folder, file = MODULES / "three", path[6:]
        elif path.startswith("models/"):
            requests += 1
            folder, file = MODELS, path[7:]
            if file.partition("-")[0] in broken:
                route.fulfill(status=404)
                return
        else:
            folder, file = output, path if Path(path).suffix else path + ".js"
        asset = (folder / file).resolve()
        if not asset.is_relative_to(folder.resolve()) or not asset.is_file():
            errors.append(f"Missing asset {path}")
            route.fulfill(status=404)
            return
        if asset.suffix == ".json":
            payload = json.loads(asset.read_text(encoding="utf-8-sig"))
            route.fulfill(
                content_type="application/javascript", body="export default " + json.dumps(payload)
            )
        else:
            mime = {".glb": "model/gltf-binary", ".html": "text/html"}.get(
                asset.suffix, "application/javascript"
            )
            route.fulfill(path=asset, content_type=mime)

    def console(message):
        # Only simulated missing model responses are intentionally noisy.
        if message.type == "error" and "404 (Not Found)" not in message.text:
            errors.append(message.text[:500])

    page = browser.new_page(service_workers="block")
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", console)
    page.route("**/*", serve)
    page.goto(ORIGIN)
    page.wait_for_function("window.ready===true", timeout=20000)
    js = page.evaluate

    def start(args=""):
        assert js(f"start({args})") == "ok"
        page.wait_for_function("S.stage.panel.atlas||S.stage.panel.failed", timeout=30000)
        js("step()")
        assert not errors, errors

    def capture(name, panel=False):
        if not screenshots:
            return
        data = js("panel()" if panel else "snap()")
        (screenshots / f"{name}.png").write_bytes(base64.b64decode(data.split(",")[1]))

    # Capability queries must not prompt for permission or touch GLBs.
    assert not js("check('restricted')") and not js("check('unsupported')")
    assert js("check('normal')") and js("S.requests") == 0 and requests == 0
    assert "浏览器未授权" in js("start('denied')")
    assert "暂不支持" in js("start('no-ref')")

    expected = json.loads(
        (output / "packages/shared-schema/extensions.json").read_text(encoding="utf-8-sig")
    )
    assert expected
    total_rays = 0
    for sex in ["female", "male"]:
        mode = "fallback" if sex == "male" else "normal"
        start(f"'{mode}','{sex}','neural','left_sciatic_nerve'")
        assert "已有" in js("start()")
        assert js('S.stage.panel.atlas.selected?.key==="sciatic_nerve_l"')
        assert js('S.stage.panel.atlas.description.includes("镜像")')
        assert js('report().heading==="后观"')
        assert js("report().kind") == ("local" if mode == "fallback" else "local-floor")
        assert js("Math.abs(S.stage.room.position.z+1.9)<0.0001")
        catalog = js("audit()")
        print("Catalog", sex, catalog, flush=True)
        assert catalog["muscle"]["points"] == 12
        assert catalog["neural"]["mirrored"] == sum(
            bool(r.get("mirrored") and r[sex]) for r in expected
        )
        assert catalog["neural"]["outlined"] >= len(expected)
        assert catalog["visceral"]["meshes"] >= 48
        rays = js("compareRays()")
        print("Rays", sex, rays, flush=True)
        total_rays += sum(v.get("n", 0) for v in rays.values())
        js('step();action("isolate");step()')
        assert js('report().meshCount===1 && report().meshes[0]==="sciatic_nerve_l"')
        capture(f"{sex}-isolated-panel", True)
        capture(f"{sex}-isolated")
        js('action("index");step()')
        assert js("S.stage.panel.page>0")
        capture(f"{sex}-mirror-directory", True)
        js('action("next");step();action("prev");step();action("index");step()')
        js('action("prev");step()')
        assert js('S.stage.panel.atlas.selected?.key==="sciatic_nerve_r"')
        assert not js('S.stage.panel.atlas.description.includes("镜像")')
        js('action("isolate");step();action("credits");step()')
        assert js("report().credits")
        capture("credits", True)
        js('key("KeyC");step();key("Digit2");key("KeyR");step();pickPart("deltoid_l");step()')
        assert js('S.stage.panel.atlas.selected?.side==="left"')
        js('action("left");step()')
        assert js("Math.abs(report().yaw+Math.PI/6)<0.001")
        js(
            'S.getVP=S.session.fakeFrame.getViewerPose;S.session.fakeFrame.getViewerPose=()=>null;step();action("reset")'
        )
        assert js("!report().hand&&Math.abs(report().yaw+Math.PI/6)<0.001")
        js('S.session.fakeFrame.getViewerPose=S.getVP;step();key("KeyR");step()')
        js('action("visceral");step();pickPart("lung_l");step();action("detail");step()')
        assert js("S.stage.magnifier.root.visible && S.stage.panel.atlas.root.scale.x===1")
        js('action("right");step()')
        assert js("S.stage.magnifier.specimen.rotation.y===S.stage.panel.atlas.root.rotation.y")
        js('key("KeyR");step();key("KeyD");step();action("next");step();key("Digit1");step()')
        assert js(
            "!S.stage.magnifier.root.visible&&S.stage.panel.atlas.selected===S.stage.panel.atlas.list[7]"
        )
        js('key("Digit1");step();action("index");step();key("Digit3");step()')
        assert js("S.stage.panel.atlas.mark.visible&&!S.stage.panel.atlas.mark.material.depthTest")
        js(
            'S.session.visibilityState="visible-blurred";S.session.dispatchEvent(new Event("visibilitychange"));action("muscle");key("Digit2");step()'
        )
        assert js('report().layer==="surface"&&!report().hand')
        js(
            'S.session.visibilityState="visible";S.session.ref.dispatchEvent(new Event("reset"));step();action("neural");step()'
        )
        js("""()=>{
            const a=S.stage.panel.atlas
            a.selectAt(a.list.findIndex(x=>x.mirrored && x.radius<.1))
            S.stage.panel.draw()
            step();action("detail");step()
        }""")
        assert js(
            "S.stage.magnifier.specimen.children[0].children[0].material===S.stage.panel.atlas.ink"
        )
        capture(f"{sex}-magnifier")
        js("S.eyes=2;step()")
        capture(f"{sex}-stereo-center")
        for side in ("panel", "magnifier"):
            js(f'lookAtSide("{side}")')
            capture(f"{sex}-stereo-{side}")
        resources = js("exitAndCheck()")
        print(f"Freed {resources} unique resources once in {sex} scene", flush=True)
        js("S.eyes=1")
    assert total_rays == 2304

    # Both optional sets must work independently and tolerate unavailable targets.
    for missing, entry in [
        (["extensions"], "sciatic_nerve_l"),
        (["nerves"], "left_vagus_nerve"),
        (["nerves", "extensions"], "sciatic_nerve_l"),
    ]:
        broken.clear()
        broken.update(missing)
        start(f"'normal','female','neural','{entry}'")
        assert not js("report().failed")
        assert js("S.stage.panel.atlas.nervesLoaded") == ("nerves" not in broken)
        assert js("S.stage.panel.atlas.extensionsLoaded") == ("extensions" not in broken)
        assert js('!S.stage.panel.atlas.canIsolate && S.stage.panel.atlas.guide.includes("未载入")')
        assert js('S.stage.panel.atlas.note.includes("未载入")')
        assert js('S.stage.panel.atlas.list.some(e=>e.key==="sciatic_nerve_l")') == (
            "extensions" not in broken
        )
        assert js('S.stage.panel.atlas.list.some(e=>e.key==="vagus_nerve_l")') == (
            "nerves" not in broken
        )
        js('action("next");step();action("exit")')
        assert js("!S.stage.scene.children.length && !S.session.cb")
    broken.clear()
    broken.add("anatomy")
    start()
    assert js("report().failed && !report().loaded")
    js('action("credits");step();action("exit")')
    broken.clear()
    assert js("start('normal')") == "ok"
    js("S.quit();S.quit()")
    page.wait_for_timeout(500)
    assert js("S.exits===7 && !S.stage.scene.children.length && !S.stage.panel.atlas")
    assert not errors, errors
    print(
        f"PASS. Two atlases, {len(expected)} extension entries, {total_rays} reference rays, 7 completed sessions. Simulated XR only."
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium", type=Path, help="Optional Chromium executable")
    parser.add_argument("--capture", type=Path, help="Write screenshots to this directory")
    args = parser.parse_args()
    if args.capture:
        args.capture.mkdir(parents=True, exist_ok=True)
    if not __debug__:
        parser.error("Enable Python assertions. Remove -O and PYTHONOPTIMIZE.")
    with TemporaryDirectory(prefix="alter-ego-webxr-") as temp:
        output = Path(temp)
        compile_scene(output)
        with sync_playwright() as p:
            browser = p.chromium.launch(
                executable_path=args.chromium,
                headless=True,
                args=["--enable-unsafe-swiftshader", "--use-angle=swiftshader"],
            )
            try:
                verify(browser, output, args.capture)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
