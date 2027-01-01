"""Touch workflow for the local synthetic demo, using headless Chromium.

Run with the separate Playwright setup in browser-tests.md:
    python -B tools/tests/ui_mobile.py --capture
Optionally pass --chromium PATH or --site PATH_TO_ANOTHER_STATIC_BUILD.
No microphone, device, shared browser, user profiles or remote services.

Screen insets are Chromium emulation. A smaller viewport stands in for a
software keyboard. This cannot validate an actual OS keyboard or WebView.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from urllib.parse import urlsplit

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import expect, sync_playwright

from ui_roundtrip import ROOT, Rig, service_url


NOTE = "今天开会时有点紧张，左肩发紧。"
NAV = ("探索", "身心助手", "更多")
# width, height, emulated safe-area top, right, bottom, left
PRIMARY = (390, 844, 30, 0, 22, 0)
SIZES = (
    (320, 640, 0, 0, 0, 0),
    (360, 800, 0, 0, 0, 0),
    (412, 915, 25, 0, 22, 0),
    (420, 460, 0, 0, 0, 0),
    (844, 390, 0, 30, 10, 30),
)


class Phone(Rig):
    def __init__(self, path, address, args):
        super().__init__(path, address)
        self.args = args
        self.start = time.monotonic()
        self.records = []
        self.meshes = []
        self.chat_requests = []
        self.note_consents = []

    def observe(self, request):
        url = urlsplit(request.url)
        if url.path.endswith(".glb"):
            self.meshes.append(Path(url.path).name)
        if request.method == "POST" and url.path == "/api/demo/companion/turn":
            body = request.post_data_json
            self.chat_requests.append(
                {"mode": body.get("mode"), "history": len(body.get("history", [])),
                 "context": body.get("useContext", False)}
            )
        if request.method == "POST" and url.path == "/api/demo/companion/note":
            self.note_consents.append(request.post_data_json.get("consent"))

    def record_step(self, step, **details):
        row = {"step": step, "seconds": round(time.monotonic() - self.start, 2), **details}
        self.records.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
        (self.path / "steps.json").write_text(
            json.dumps(self.records, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    def capture(self, name, wait=450):
        if wait:
            self.page.wait_for_timeout(wait)
        if self.args.capture:
            self.snap(name)
        overflow = self.page.evaluate(
            "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"
        )
        assert overflow <= 1, (name, "document width overflow", overflow)

    def resize(self, bounds):
        w, h, top, right, bottom, left = bounds
        self.page.set_viewport_size({"width": w, "height": h})
        self.insets = dict(top=top, right=right, bottom=bottom, left=left)
        self.cdp.send("Emulation.setSafeAreaInsetsOverride", {"insets": self.insets})
        self.page.wait_for_timeout(450)
        reported = self.page.evaluate(
            """() => {
              let e = document.createElement('div')
              e.style.cssText = 'position:fixed;visibility:hidden;inset:0;' +
                'padding:env(safe-area-inset-top) env(safe-area-inset-right) ' +
                'env(safe-area-inset-bottom) env(safe-area-inset-left)'
              document.body.appendChild(e)
              const css = getComputedStyle(e)
              const result = [innerWidth, innerHeight, ...['Top','Right','Bottom','Left']
                .map(edge => parseFloat(css['padding'+edge]))]
              e.remove()
              return result
            }"""
        )
        assert tuple(reported) == bounds, ("viewport/insets", reported, bounds)

    def reachable(self, element, min_hit=0):
        expect(element).to_be_visible()
        box = element.bounding_box()
        assert box, "No layout box"
        x, y, width, height = (box[k] for k in ("x", "y", "width", "height"))
        v = self.page.viewport_size
        i = self.insets
        assert x >= i["left"] - 1 and y >= i["top"] - 1, ("inset", box, i)
        assert x + width <= v["width"] - i["right"] + 1, ("right inset", box, i)
        assert y + height <= v["height"] - i["bottom"] + 1, ("bottom inset", box, i)
        assert min(width, height) + 0.5 >= min_hit, ("small target", box, min_hit)
        assert element.evaluate(
            """el => {
                const b = el.getBoundingClientRect()
                return el.contains(document.elementFromPoint(b.x + b.width/2, b.y + b.height/2))
            }"""
        ), ("target center covered", str(element), box)
        return [round(n) for n in (x, y, width, height)]

    def home(self):
        self.reachable(self.btn("返回分身大厅"), 44)
        self.reachable(self.btn("演示档案"), 44)
        return {name: self.reachable(self.btn(name), 44) for name in NAV}

    def tap(self, name):
        self.btn(name).tap()

    def back(self):
        # The test browser only contains our local page. Android's platform
        # Back gesture invokes history traversal in a supporting container.
        self.page.go_back(wait_until="commit")
        self.page.wait_for_timeout(500)
        assert self.page.url.startswith(self.address + "/"), "Back left the app"

    def state(self):
        # Use the page's own newly unlocked synthetic session. Read only this
        # process' loopback state, never a URL supplied by the running page.
        response = self.page.request.get(self.address + "/api/demo/state", max_redirects=0)
        assert response.ok, response.status
        state = response.json()
        response.dispose()
        assert state["demo"] is True
        return {k: state[k] for k in ("revision", "events", "sessions", "rows", "current")}

    def touch(self, kind, points):
        self.cdp.send(
            "Input.dispatchTouchEvent",
            {
                "type": kind,
                "touchPoints": [
                    {"x": round(x), "y": round(y), "id": n}
                    for n, (x, y) in enumerate(points, start=1)
                ],
            },
        )
        self.page.wait_for_timeout(30)

    def swipe(self, positions):
        self.touch("touchStart", positions[0])
        try:
            for points in positions[1:]:
                self.touch("touchMove", points)
        finally:
            self.touch("touchEnd", [])
        self.page.wait_for_timeout(950)


def startup(q):
    p = q.page
    expect(p.locator(".workbench")).to_be_visible()
    expect(p.locator(".bodyScene[data-ready=yes] canvas").first).to_be_visible(timeout=75000)
    q.capture("01-home", 1100)
    assert p.evaluate("() => navigator.maxTouchPoints > 0 && matchMedia('(pointer:coarse)').matches")
    assert q.meshes and all("skin" in file for file in q.meshes), (
        "Unexpected initial model downloads",
        q.meshes,
    )
    q.record_step("phone", browser=q.browser.version, home=q.home(), requests=list(q.meshes))
    for w, h, *edges in SIZES:
        q.resize((w, h, *edges))
        q.capture(f"home-{w}x{h}")
        q.record_step("resize", size=[w, h], insets=q.insets, targets=q.home())
    q.resize(PRIMARY)


def gestures(q):
    p = q.page
    canvas = p.locator(".stageWrap canvas").first
    box = canvas.bounding_box()
    assert box
    probe = canvas.evaluate_handle(
        """el => {
           const ids = new Set()
           const facts = {maxPointers:0, moves:0}
           const listener = e => {
             if(e.pointerType !== 'touch' || !e.isTrusted) return
             if(e.type === 'pointerdown') ids.add(e.pointerId)
             if(e.type === 'pointerup' || e.type === 'pointercancel') ids.delete(e.pointerId)
             if(e.type === 'pointermove') facts.moves++
             facts.maxPointers = Math.max(facts.maxPointers, ids.size)
           }
           const kinds = ['pointerdown','pointermove','pointerup','pointercancel']
           for(const k of kinds) el.addEventListener(k, listener, true)
           return () => {
             for(const k of kinds) el.removeEventListener(k, listener, true)
             return facts
           }
        }"""
    )
    x = box["x"] + box["width"] * 0.5
    y = box["y"] + box["height"] * 0.5
    # The scene reports its rendered heading, not the requested angle. For
    # zoom we use a live projected shoulder anchor. Document zoom alone or
    # comparing animated screenshots cannot distinguish these gestures.
    marker = p.locator(".floatingAnchor")
    expect(marker).to_have_count(1)
    compass = p.locator(".orientation span")

    def heading():
        return int(compass.text_content().split()[-1].rstrip("°"))

    def point():
        return marker.evaluate(
            """el => {const b = el.getBoundingClientRect(); return [Math.round(b.x), Math.round(b.y)]}"""
        )

    start = point()
    initial_angle = heading()
    q.swipe([[(x - n * 8, y)] for n in range(11)])
    rotated = point()
    delta = (initial_angle - heading()) % 360
    assert 35 <= delta <= 60, ("drag did not rotate", initial_angle, heading())
    q.capture("02-rotated", 0)
    # Limit magnification so the label does not relocate under the marker
    # when its normal position reaches the top edge.
    q.swipe([[(x - radius, y), (x + radius, y)] for radius in range(50, 61)])
    enlarged = point()
    assert abs(enlarged[1] - y) >= abs(rotated[1] - y) + 16, ("pinch did not zoom", rotated, enlarged)
    assert abs(p.evaluate("() => visualViewport.scale") - 1) < 0.01, "Browser zoom changed instead"
    q.capture("03-pinch", 0)
    events = probe.evaluate("finish => finish()")
    probe.dispose()
    assert events["maxPointers"] == 2 and events["moves"] > 0, events
    q.record_step(
        "trusted-touch", degrees=delta, initial=start, after_drag=rotated, after_pinch=enlarged, **events
    )
    # Restore default framing with the inverse gestures.
    q.swipe([[(x - radius, y), (x + radius, y)] for radius in range(60, 49, -1)])
    q.swipe([[(x + n * 8, y)] for n in range(11)])
    restored = point()
    assert max(abs(a - b) for a, b in zip(start, restored)) <= 10, ("inverse gestures", start, restored)
    q.record_step("inverse-gestures", restored=restored)
    # Repeat the midline regression with a real touch target. Previously this
    # picked a wrist on either side of the abdomen.
    canvas.tap(position={"x": box["width"] / 2, "y": box["height"] * 0.419})
    expect(q.btn("下腹部 · 结构详情")).to_be_visible()
    q.capture("03-abdomen", 1100)
    q.tap("回到全身")
    expect(q.btn("下腹部 · 结构详情")).to_be_hidden()
    q.record_step("touch-pick", region="下腹部")


def menus(q):
    for opener, target in (("探索", "打开解剖目录"), ("更多", "研究室"), ("身心助手", None)):
        q.tap(opener)
        locator = q.btn(target) if target else q.aria("告诉身心助手")
        expect(locator).to_be_visible()
        q.capture(f"04-{opener}")
        q.back()
        expect(locator).to_be_hidden()
        q.home()
        q.record_step("back", from_page=opener)
    q.tap("更多")
    q.tap("记录感受")
    quick = q.aria("记录感受或查看身体部位")
    expect(quick).to_be_visible()
    q.back()
    expect(quick).to_be_hidden()
    expect(q.btn("记录感受")).to_be_visible()
    q.back()
    q.home()
    q.record_step("nested-back")

    # The full-screen composer should remain reachable even with a narrow
    # header or a landscape notch. Keep this chat empty and unsent.
    q.tap("身心助手")
    text = q.aria("告诉身心助手")
    expect(text).to_be_visible()
    for bounds in (SIZES[0], SIZES[-1]):
        q.resize(bounds)
        q.capture(f"assistant-{bounds[0]}x{bounds[1]}")
        q.reachable(q.btn("对话设置"), 44)
        q.reachable(q.btn("返回分身"), 44)
        q.record_step("composer", size=bounds[:2], field=q.reachable(text, 44))
    q.resize(PRIMARY)
    q.back()
    q.home()


def conversation(q):
    p = q.page
    baseline = q.state()
    assert all("skin" in f for f in q.meshes), ("Heavy models loaded before exploration", q.meshes)
    q.tap("身心助手")
    text = q.aria("告诉身心助手")
    text.fill("我只想聊聊，不要记录。")
    q.tap("发送消息")
    expect(p.locator(".ae-reply").last).to_be_visible(timeout=90000)
    expect(q.btn("整理记录")).to_be_disabled()
    assert not q.chat_requests[-1]["context"], "Health context enabled by default"
    assert q.state() == baseline, "Private conversation changed persistent data"

    # Context permission is independent of consent to save a diary entry.
    # Returning from settings must leave the assistant open.
    q.tap("对话设置")
    opt_in = p.get_by_role("switch", name="结合身体记录")
    expect(opt_in).not_to_be_checked()
    opt_in.tap()
    expect(opt_in).to_be_checked()
    q.tap("一起梳理")
    q.back()
    expect(text).to_be_visible()
    text.fill("最近开会时总是紧张，睡得也不好。")
    q.tap("发送消息")
    expect(p.locator(".ae-reply")).to_have_count(2, timeout=90000)
    assert q.chat_requests[-1] == {"mode": "explore", "context": True, "history": 0}
    metrics = p.locator(".ae-data")
    metrics.locator("summary").tap()
    expect(metrics).to_contain_text("演示数据")
    q.capture("05-context")
    assert q.state() == baseline, "Context permission unexpectedly wrote to the diary"
    q.record_step("context-opt-in", revision=baseline["revision"])
    q.tap("对话设置")
    q.tap("清空对话")
    q.tap("确认清空")
    expect(p.locator(".ae-reply")).to_have_count(0)
    expect(text).to_have_value("")
    assert q.state() == baseline, "Temporary conversation or reset wrote a diary entry"
    q.record_step("clear-conversation", revision=baseline["revision"])
    text.tap()
    # Equivalent to a keyboard reducing the available viewport. No software
    # keyboard was invoked. Preserve the same width, safe-area and text focus.
    q.resize((390, 490, 30, 0, 0, 0))
    expect(text).to_be_focused()
    text.fill(NOTE)
    q.capture("05-reduced-height")
    q.record_step(
        "keyboard-sized-viewport",
        field=q.reachable(text),
        send=q.reachable(q.btn("发送消息"), 44),
    )
    q.tap("发送消息")
    q.resize(PRIMARY)
    expect(p.locator(".ae-reply").last).to_be_visible(timeout=90000)
    q.capture("06-reply", 650)
    assert q.chat_requests[-1]["history"] == 0, "Cleared history returned"
    assert not q.chat_requests[-1]["context"], "Health context still active after reset"
    assert q.state() == baseline, "Unconfirmed conversation changed persistent data"
    q.tap("在分身上看左肩部")
    expect(q.btn("左肩部")).to_be_visible()
    expect(p.locator(".bodyScene[data-ready=yes] canvas").first).to_be_visible(timeout=75000)
    q.capture("06-shoulder", 1100)
    assert q.state() == baseline, "Inspecting the region changed persistent data"
    q.tap("身心助手")
    expect(p.locator(".ae-reply")).to_have_count(1)
    q.tap("整理记录")
    expect(q.btn("确认写入日记")).to_be_visible()
    expect(q.aria("写入演示档案的文字")).to_have_value(NOTE)
    q.capture("07-review")
    q.back()
    expect(q.btn("确认写入日记")).to_be_hidden()
    expect(p.locator(".ae-reply")).to_have_count(1)
    q.tap("整理记录")
    assert q.state() == baseline, "Opening review changed persistent data"
    assert not q.note_consents, "Unexpected persistence attempt before explicit confirmation"
    q.record_step("consent-before", revision=baseline["revision"])
    q.tap("确认写入日记")
    expect(q.btn("确认写入日记")).to_be_hidden(timeout=90000)
    q.capture("08-confirmed", 1000)
    q.home()
    after = q.state()
    assert q.note_consents == [True], "Expected exactly one explicit authorization"
    assert after["revision"] == baseline["revision"] + 1, "Exactly one archive update expected"
    assert len(after["events"]) == len(baseline["events"]) + 1
    event = after["events"][-1]
    assert "身心助手" in event.get("source", ""), "Unattributed diary"
    assert event["text"] == NOTE, "Only the reviewed words should have been saved"
    assert event["regionId"] == "left_shoulder", "Incorrect body anchor on confirmed diary"
    assert after["events"][:-1] == baseline["events"], "Previous diary entries changed"
    assert after["sessions"][1:] == baseline["sessions"], "Exactly one new session expected"
    assert event["sessionId"] == after["current"]["id"] == after["sessions"][0]["id"]
    assert after["rows"] == baseline["rows"], "Diary unexpectedly changed metric rows"
    p.reload(wait_until="domcontentloaded")
    expect(p.locator(".bodyScene[data-ready=yes] canvas").first).to_be_visible(timeout=75000)
    q.capture("09-reopened", 900)
    assert q.state() == after, "Confirmed diary not restored"
    q.tap("身心助手")
    expect(q.aria("告诉身心助手")).to_be_visible()
    assert not p.locator(".ae-reply").count(), "Temporary chat still visible after reload"
    q.back()
    q.home()
    q.record_step("consent-after", revision=after["revision"], region=event["regionId"],
                  entries=len(after["events"]), sessions=len(after["sessions"]))


def atlas(q):
    p = q.page
    assert not any("nerves" in f or "extensions" in f for f in q.meshes), q.meshes
    q.tap("探索")
    q.tap("神经通路")
    expect(q.btn("神经通路")).to_be_hidden()
    p.wait_for_load_state("networkidle", timeout=45000)
    expect(p.locator(".bodyScene[data-ready=yes] canvas").first).to_be_visible(timeout=75000)
    q.capture("10-neural", 1300)
    for name in ("nerves", "extensions"):
        assert any(name in f for f in q.meshes), ("Missing deferred model", name, q.meshes)
    q.record_step("on-demand", requests=q.meshes)
    q.tap("探索")
    q.tap("打开解剖目录")
    q.aria("搜索结构").fill("左杏仁核")
    p.locator(".catalogList button").first.tap()
    q.capture("11-brain", 1250)
    q.aria("左杏仁体 · 结构详情").tap()
    q.tap("单独显示")
    q.capture("12-isolated", 1100)
    expect(p.locator("aside.structurePanel")).to_have_count(0)
    q.record_step("anatomy")


def browser_test(args, path, url):
    q = Phone(path, url.partition("/#")[0], args)
    with sync_playwright() as pw:
        opt = {}
        if args.chromium:
            opt["executable_path"] = args.chromium.resolve(strict=True)
        elif Path(pw.chromium.executable_path).is_file():
            opt["executable_path"] = pw.chromium.executable_path
        browser = pw.chromium.launch(headless=True, args=["--enable-unsafe-swiftshader"], **opt)
        q.browser = browser
        ctx = browser.new_context(
            locale="zh-CN",
            viewport={"width": PRIMARY[0], "height": PRIMARY[1]},
            timezone_id="Asia/Shanghai",
            is_mobile=True,
            has_touch=True,
            device_scale_factor=1,
            service_workers="block",
            permissions=[],
        )
        ctx.route("**/*", q.allow_local)
        ctx.route_web_socket("**/*", q.block_socket)
        page = ctx.new_page()
        q.bind(page)
        q.cdp = ctx.new_cdp_session(page)
        page.set_default_timeout(args.timeout * 1000)
        expect.set_options(timeout=args.timeout * 1000)
        page.on("request", q.observe)
        try:
            try:
                page.goto(url, wait_until="domcontentloaded")
            except PlaywrightError:
                raise RuntimeError("Cannot open local app. See service.log.") from None
            q.resize(PRIMARY)
            for test in (startup, gestures, menus, conversation, atlas):
                test(q)
            assert not q.requests, "Outbound attempts blocked."
            unexpected = [message for message in q.errors if not message.startswith("warning ")]
            assert not unexpected, unexpected
        except Exception:
            try:
                q.snap("problem")
            except (OSError, PlaywrightError):
                print("Could not save failure screenshot.", flush=True)
            raise
        finally:
            report = {"outbound": q.requests, "browser": q.errors, "requests": q.meshes}
            (path / "browser.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf-8")
            print("Outbound attempts", len(q.requests), flush=True)
            ctx.close()
            browser.close()


def main():
    if not __debug__:
        raise RuntimeError("Run with assertions enabled. Do not pass -O.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium", type=Path)
    parser.add_argument("--artifacts", type=Path)
    parser.add_argument("--site", type=Path, default=ROOT / "apps/web/out")
    parser.add_argument("--timeout", type=int, default=30)
    parser.add_argument("--capture", action="store_true")
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("Choose a positive timeout")
    if args.chromium and not args.chromium.is_file():
        parser.error("Choose an installed Chromium executable")
    site = args.site.resolve(strict=True)
    py = ROOT / "runtime/python/python.exe"
    launch = ROOT / "apps/api/launch.py"
    for file in (py, launch, site / "index.html"):
        if not file.is_file():
            raise FileNotFoundError(file)
    work = (args.artifacts or Path(tempfile.gettempdir()) / "ALTER-EGO-acceptance").resolve()
    if work.is_relative_to(ROOT) or work.is_relative_to(site):
        parser.error("Artifacts must be outside the application and static build")
    work.mkdir(exist_ok=True, parents=True)
    path = Path(tempfile.mkdtemp(prefix="touch-", dir=work)).resolve()
    if path.parent != work:
        raise RuntimeError("Unexpected test output directory")
    print("Run directory", path, flush=True)
    env = {
        **os.environ,
        "ALTER_EGO_DATA": str(path / "synthetic"),
        "PYTHONUTF8": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    for key in ("PYTHONPATH", "PYTHONHOME", "ALTER_EGO_DISABLE_LLM", "ALTEGO_LLM",
                "ALTER_EGO_DEV_PLAINTEXT", "ALTER_EGO_SPEECH_MODEL"):
        env.pop(key, None)
    cmd = [py, "-B", "-u", launch, "--managed", "--port", "0", "--static", site]
    with (path / "service.log").open("w", encoding="utf-8") as log:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stdin=subprocess.PIPE,
            stderr=log,
            text=True,
            encoding="utf-8",
            cwd=ROOT,
            env=env,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            browser_test(args, path, service_url(proc, args.timeout))
        finally:
            if proc.poll() is None:
                try:
                    proc.communicate("STOP\n", timeout=35)
                except subprocess.TimeoutExpired:
                    proc.terminate()
                    proc.wait()
            print("Service exit", proc.returncode, flush=True)
        if proc.returncode:
            raise RuntimeError("Service failed to exit normally.")
    print("PASS mobile checks")


if __name__ == "__main__":
    main()
