"""Headless acceptance via the shipped desktop service and Chromium.

Run from the extracted project with Python 3.10+, Playwright and its Chromium
already installed in a separate test environment:

    python tools/tests/ui_roundtrip.py --gl --capture

Each run creates a fresh synthetic dossier in an isolated temporary directory.
No user profile, microphone, or live data is used. The bundled app is
unmodified. No network installation runs in this script.
"""

from __future__ import annotations

import argparse
import json
import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
CHECKS = {
    "story": ["llm", "channels", "challenge", "checkpoint", "past-talk"],
    "fork": ["fork", "follow"],
    "series": ["series", "protocol"],
    "visit": ["clinical-versions"],
    "personal": [
        "empty-personal",
        "stress-only",
        "reject-example",
        "demo-example-preview",
    ],
}
CHECKS["all"] = [step for steps in CHECKS.values() for step in steps] + ["persistence"]


def service_url(proc, timeout):
    # Capture the single-use link through a pipe. Do not put it in test reports.
    messages = queue.Queue(maxsize=1)

    def read_first():
        messages.put(proc.stdout.readline().strip())

    reader = threading.Thread(target=read_first, daemon=True)
    reader.start()
    try:
        ready = messages.get(timeout=timeout)
    except queue.Empty:
        proc.terminate()
        proc.wait(timeout=10)
        raise RuntimeError("Service startup timed out. See service.log.") from None
    if not re.fullmatch(r"READY http://127\.0\.0\.1:\d+/#start=\S+", ready):
        raise RuntimeError("Service failed to start. See service.log.")
    return ready.partition(" ")[2]


class Rig:
    def __init__(self, path, address):
        self.path = path
        self.address = address
        self.requests = []
        self.errors = []

    def allow_local(self, route):
        if route.request.url.startswith((self.address + "/", "blob:", "data:")):
            return route.continue_()
        self.requests.append(urlsplit(route.request.url).hostname or "unknown")
        route.abort()

    def block_socket(self, route):
        self.requests.append(urlsplit(route.url).hostname or "unknown")
        route.close()

    def bind(self, page):
        self.page = page
        page.on("pageerror", lambda exc: self.record("pageerror", str(exc)))
        page.on(
            "console",
            lambda msg: (
                self.record(msg.type, msg.text)
                if msg.type in ("error", "warning")
                else None
            ),
        )
        page.on(
            "response",
            lambda res: (
                self.record(str(res.status), urlsplit(res.url).path)
                if res.status >= 400
                else None
            ),
        )

    def record(self, kind, text):
        detail = re.sub(r"#[^\s]+=[^\s]+", "", text)
        line = f"{kind} {detail}".splitlines()[0][:360]
        if line not in self.errors:
            self.errors.append(line)

    def snap(self, name, wait=0):
        if wait:
            self.page.wait_for_timeout(wait)
        self.page.screenshot(path=self.path / f"{name}.png", timeout=60000)

    def btn(self, name):
        return self.page.get_by_role("button", name=name, exact=True)

    def aria(self, name):
        return self.page.get_by_label(name, exact=True)

    def click(self, name):
        self.btn(name).click()


@contextmanager
def rig(name, *, gl=False, chromium=None, artifacts=None, timeout=45):
    py = ROOT / "runtime/python/python.exe"
    launch = ROOT / "apps/api/launch.py"
    site = ROOT / "apps/web/out"
    for file in (py, launch, site / "index.html"):
        if not file.is_file():
            raise FileNotFoundError(file)

    work = (artifacts or Path(tempfile.gettempdir()) / "ALTER-EGO-acceptance").resolve()
    if work.is_relative_to(ROOT):
        raise ValueError(
            "Choose an artifacts directory outside the application folder."
        )
    work.mkdir(exist_ok=True, parents=True)
    path = Path(tempfile.mkdtemp(prefix=f"{name}-", dir=work)).resolve()
    if path.parent != work:
        raise RuntimeError("Unexpected test output location.")
    print(f"Run directory {path}", flush=True)
    env = {
        **os.environ,
        "ALTER_EGO_DATA": str(path / "synthetic"),
        "PYTHONUTF8": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    for key in (
        "PYTHONPATH",
        "PYTHONHOME",
        "ALTER_EGO_DISABLE_LLM",
        "ALTEGO_LLM",
        "ALTER_EGO_DEV_PLAINTEXT",
        "ALTER_EGO_SPEECH_MODEL",
    ):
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
            url = service_url(proc, timeout)
            qa = Rig(path, url.partition("/#")[0])
            with sync_playwright() as pw:
                args = ["--enable-unsafe-swiftshader"] if gl else ["--disable-webgl"]
                options = {}
                if chromium is not None:
                    options["executable_path"] = chromium.resolve(strict=True)
                elif Path(pw.chromium.executable_path).is_file():
                    options["executable_path"] = pw.chromium.executable_path
                browser = pw.chromium.launch(headless=True, args=args, **options)
                ctx = browser.new_context(
                    locale="zh-CN",
                    timezone_id="Asia/Shanghai",
                    permissions=[],
                    viewport={"width": 1440, "height": 900},
                    service_workers="block",
                )
                ctx.route("**/*", qa.allow_local)
                ctx.route_web_socket("**/*", qa.block_socket)
                page = ctx.new_page()
                qa.bind(page)
                try:
                    try:
                        page.goto(url, wait_until="domcontentloaded")
                    except PlaywrightError:
                        raise RuntimeError(
                            "Cannot open local app. See service.log."
                        ) from None
                    page.locator(".workbench").wait_for(timeout=timeout * 1000)
                    if gl:
                        page.locator(".bodyScene[data-ready=yes]").first.wait_for(
                            timeout=max(75000, timeout * 1000)
                        )
                        expect(page.locator(".bodyScene canvas").first).to_be_visible()
                    yield qa
                    if qa.requests:
                        raise AssertionError("Outbound requests blocked.")
                    unexpected = [
                        line
                        for line in qa.errors
                        if not line.startswith("warning ")
                        and (gl or "webgl context" not in line.lower())
                    ]
                    if unexpected:
                        raise AssertionError(unexpected)
                except Exception:
                    try:
                        qa.snap("problem")
                    except (OSError, PlaywrightError):
                        print("Could not save the failure screenshot.", flush=True)
                    raise
                finally:
                    report = {
                        "outbound": qa.requests,
                        "messages": qa.errors,
                        "webgl": gl,
                    }
                    (path / "browser.json").write_text(
                        json.dumps(report, ensure_ascii=False, indent=2),
                        encoding="utf-8",
                    )
                    print("Outbound attempts", len(qa.requests), flush=True)
                    ctx.close()
                    browser.close()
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


NOTE = "今天上午开会时我心情很平静，傍晚左肩又开始发紧。"
DISPUTE = "没开会时左肩也会发紧，昨天背包走了很久，背包很重。"
CHECKPOINT = "合成回放 · 第一次封存"
PLAN = "合成回放 · 14 日观察"
HOSPITAL = "合成复核门诊"
OLD = "模拟记录甲，描述左肩感受"
NEW = "模拟记录乙，更正左肩感受的时点"


def validate(q, args):
    page = q.page
    page.set_default_timeout(args.timeout * 1000)
    dialog = page.locator("dialog[open]")
    panel = page.locator(".floatingPanel")
    send_field = page.get_by_label("记录感受或查看身体部位", exact=True)
    expect.set_options(timeout=args.timeout * 1000)
    events = []
    start = time.monotonic()

    def success(stage, **details):
        entry = {
            "step": stage,
            "elapsed": round(time.monotonic() - start, 2),
            **details,
        }
        events.append(entry)
        print(json.dumps(entry, ensure_ascii=False), flush=True)
        (q.path / "events.json").write_text(
            json.dumps(events, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        if args.capture:
            q.snap(f"{len(events):02d}-{stage}", 150)

    def close():
        q.click("关闭窗口")
        expect(dialog).to_have_count(0)

    def title(txt):
        expect(dialog.locator("h2").first).to_have_text(txt)

    def submit(line):
        send_field.fill(line)
        q.click("发送记录")
        expect(send_field).to_have_value("")

    def menu(part):
        dialog.locator(".bigLinks button").filter(has_text=part).click()

    def switch(current, other):
        q.click(current)
        page.locator(".profileList button").filter(has_text=other).click()
        expect(page.locator(".profileSwitch")).to_have_text(other)

    try:
        expect(page.locator(".profileSwitch")).to_have_text("演示档案")
        if args.flows in ("all", "story"):
            submit(NOTE)
            expect(panel).to_contain_text(NOTE)
            q.click("查看身心回路")
            expect(panel).to_contain_text("左肩")
            expect(panel).to_contain_text("开会")
            expect(panel).to_contain_text("平静")
            q.click("解释依据与反例")
            title("这条解释从哪里来")
            dialog.locator("summary").filter(has_text="本次运行方式").click()
            meta = dialog.locator("details").filter(has_text="本次运行方式")
            expect(meta).to_contain_text("Qwen3")
            expect(meta).to_contain_text("候选片段")
            expect(meta).to_contain_text("8 个处理节点")
            success("llm", run=meta.inner_text()[:100])
            close()
            before = panel.locator(".mainHypo").inner_text()
            deltas = []
            for channel in ("心理通道", "生理通道"):
                q.click(channel)
                expect(q.btn(channel)).to_have_attribute("aria-pressed", "true")
                expect(panel.locator(".trialNote")).to_contain_text("30%")
                deltas.append(panel.locator(".trialNote").inner_text())
            assert deltas[0] != deltas[1], deltas
            q.click("还原")
            expect(panel.locator(".trialNote")).to_have_count(0)
            success("channels", changes=deltas)
            q.click("我觉得不是这样")
            title("我觉得不是这样")
            dialog.locator("textarea").fill(DISPUTE)
            q.click("提交反例并重算")
            expect(dialog).to_have_count(0)
            correction = panel.locator(".correction")
            expect(correction).to_contain_text("已修正")
            ratios = re.findall(r"(\d+(?:\.\d+)?)%", correction.inner_text())
            assert len(ratios) == 2 and float(ratios[0]) > float(ratios[1]), ratios
            after = panel.locator(".mainHypo").inner_text()
            assert after != before
            success("challenge", before=before, after=after, reweight=ratios)
            q.click("解释依据与反例")
            expect(dialog).to_contain_text(DISPUTE)
            close()
            page.locator("footer").get_by_role("button", name="封存此刻").click()
            title("封存此刻")
            dialog.locator("input[type=text], input:not([type])").fill(CHECKPOINT)
            dialog.get_by_role("checkbox").check()
            q.click("封存当前状态")
            expect(dialog).to_have_count(0)
            q.click("时间支线")
            cp = panel.locator(".checkpoint").filter(has_text=CHECKPOINT)
            expect(cp).to_have_attribute("aria-pressed", "true")
            expect(panel).to_contain_text("跨期对照")
            q.click("存档详情")
            expect(dialog).to_contain_text("完整性校验通过")
            dialog.locator("summary").filter(has_text="日记").click()
            expect(dialog).to_contain_text(NOTE)
            expect(dialog).to_contain_text(DISPUTE)
            success("checkpoint")
            close()
            q.click("模拟对话")
            title("与过去的自己对话")
            expect(dialog).to_contain_text("基于历史记录的模拟推演")
            expect(dialog).to_contain_text(CHECKPOINT)
            q.click("那时左肩还会紧吗？")
            transcript = dialog.locator(".transcript")
            transcript.locator("summary").first.click()
            expect(transcript).to_contain_text("左肩")
            expect(transcript).to_contain_text(
                re.compile(re.escape(DISPUTE) + "|" + re.escape(NOTE))
            )
            q.click("当时睡得怎么样？")
            expect(transcript.locator(":scope > div")).to_have_count(2)
            success("past-talk", reply=transcript.inner_text()[-150:])
            close()
        if args.flows in ("all", "fork"):
            q.click("时间支线")
            q.click("平行未来")
            q.click("90 天")
            expect(q.btn("90 天")).to_have_attribute("aria-pressed", "true")
            branches = panel.get_by_role("group", name="选择试算支线").get_by_role(
                "button"
            )
            expect(branches).to_have_count(3)
            branches.nth(2).click()
            expect(branches.nth(2)).to_have_attribute("aria-pressed", "true")
            expect(panel).to_contain_text("第 90 天")
            expect(panel).to_contain_text("回测")
            success("fork", branches=branches.all_inner_texts())
            q.click("保存 C 支线待随访 · 90 天")
            title("支线随访")
            expect(dialog).to_contain_text(re.compile(r"0\s*/\s*90\s*天"))
            expect(dialog).to_contain_text("等待后续全身疼痛自评")
            success("follow")
            close()
        if args.flows in ("all", "series"):
            q.click("研究室")
            title("研究室")
            menu("个人时序对照")
            title("个人时序对照")
            q.aria("下图日期与上图的间隔").select_option(value="1")
            q.aria("上图指标").select_option(value="sleep")
            q.aria("下图指标").select_option(value="pain")
            expect(dialog).to_contain_text("90% 重抽样范围")
            slider = dialog.get_by_role("slider", name="按日期查看两条记录")
            expect(slider).to_be_visible()
            slider.press("End")
            n = int(slider.get_attribute("aria-valuenow"))
            q.click("上一日")
            expect(slider).to_have_attribute("aria-valuenow", str(n - 1))
            q.click("下一日")
            expect(slider).to_have_attribute("aria-valuenow", str(n))
            q.click("放大到 30 天")
            expect(q.btn("看全期")).to_be_visible()
            q.click("看全期")
            counter = dialog.get_by_role("button", name=re.compile("查看.*反例"))
            counter.click()
            expect(dialog).to_contain_text("查看下一对反例")
            success("series", days=n, examples=counter.inner_text())
            q.click("返回上一页")
            title("研究室")
            menu("前瞻观察")
            title("前瞻观察")
            q.click("新建计划")
            form = dialog.get_by_role("form", name="登记单人观察计划")
            form.get_by_role("textbox").fill(PLAN)
            form.get_by_role("radio", name="14 天").check()
            q.click("登记并锁定")
            expect(dialog).to_contain_text(PLAN)
            expect(dialog).to_contain_text("原假设已锁定")
            expect(dialog).to_contain_text("待开始")
            success("protocol")
            close()
        if args.flows in ("all", "visit"):
            q.click("医患共看")
            q.btn("新增就诊记录").last.click()
            title("就诊记录")
            dlg = dialog
            dlg.locator("input[type=date]").fill("2026-07-01")
            dlg.get_by_placeholder("按原件填写全称").fill(HOSPITAL)
            dlg.get_by_placeholder("就诊科室").fill("模拟复查科")
            dlg.get_by_label(re.compile("诊断原文")).fill(OLD)
            dlg.get_by_label("就诊时的依据").fill("左肩自述\n模拟复查")
            dlg.get_by_label("关联部位").select_option(value="left_shoulder")
            dlg.get_by_placeholder("未自评可留空").fill("3")
            q.click("保存记录")
            expect(dialog).to_have_count(0)
            visit = panel.locator(".visit").filter(has_text=HOSPITAL)
            expect(visit).to_contain_text("v1")
            visit.click()
            q.click("修订最新版")
            dlg.get_by_label(re.compile("诊断原文")).fill(NEW)
            q.click("保存为第 2 版")
            expect(dialog).to_have_count(0)
            expect(visit).to_contain_text("v2")
            visit.click()
            hist = dialog.get_by_role("region", name="只读版本记录")
            expect(hist).to_contain_text(NEW)
            hist.locator("select").select_option(index=1)
            hist.get_by_label("只看差异").check()
            expect(hist).to_contain_text(OLD)
            expect(hist).to_contain_text(NEW)
            expect(hist).to_contain_text("1 项不同")
            success("clinical-versions", change=hist.locator("dl").inner_text())
            close()
        if args.flows in ("all", "personal"):
            switch("演示档案", "个人档案")
            expect(panel).to_contain_text("我的分身")
            q.click("我的资料")
            expect(dialog).to_contain_text("0 天指标 · 0 条日记 · 0 份报告 · 0 张照片")
            close()
            q.click("时间支线")
            expect(panel.locator(".checkpoint")).to_have_count(0)
            q.click("医患共看")
            expect(panel).to_contain_text("0 次就诊 · 0 份版本")
            q.click("分身大厅")
            q.click("研究室")
            expect(dialog).to_contain_text("0 个记录日")
            close()
            success("empty-personal")
            submit("今天我的压力4分。")
            title("核对自述数值")
            expect(dialog).to_contain_text("压力")
            expect(dialog).not_to_contain_text("全身疼痛")
            expect(dialog.get_by_role("checkbox")).to_have_count(1)
            expect(dialog.get_by_role("checkbox")).to_be_checked()
            q.click("确认记录")
            expect(dialog).to_have_count(0)
            expect(panel).not_to_contain_text("查看身心回路")
            q.click("身心回路")
            expect(panel).to_contain_text("没有生成回路")
            q.click("研究室")
            expect(dialog).to_contain_text("1 个记录日")
            menu("个人时序对照")
            q.aria("上图指标").select_option(value="stress")
            q.aria("下图指标").select_option(value="pain")
            q.aria("下图日期与上图的间隔").select_option(value="0")
            expect(dialog).to_contain_text("这段时间没有自述疼痛记录")
            expect(dialog).to_contain_text("4 分")
            success("stress-only", summary=dialog.inner_text()[:170])
            close()
            q.click("导入资料")
            title("导入资料")
            with page.expect_download() as download:
                dialog.get_by_role("link", name="数据样例").click()
            sample = q.path / "sample.csv"
            download.value.save_as(sample)
            dialog.get_by_label("本地资料文件").set_input_files(sample)
            expect(dialog).to_contain_text(re.compile("模拟样例仅供演示|模拟样例不能"))
            expect(
                dialog.get_by_role(
                    "button", name=re.compile(r"^(确认导入|保存|仅保存)")
                )
            ).to_have_count(0)
            close()
            q.click("我的资料")
            expect(dialog).to_contain_text("1 天指标 · 1 条日记 · 0 份报告 · 0 张照片")
            success("reject-example")
            close()
            switch("个人档案", "演示档案")
            q.click("导入资料")
            dialog.get_by_label("本地资料文件").set_input_files(sample)
            expect(dialog).to_contain_text("预览，尚未写入")
            expect(
                dialog.get_by_role("button", name="确认导入", exact=True)
            ).to_be_enabled()
            success("demo-example-preview")
            close()
        if args.flows == "all":
            page.reload(wait_until="domcontentloaded")
            expect(page.locator(".profileSwitch")).to_have_text("演示档案")
            expect(panel).to_contain_text(NOTE)
            q.click("时间支线")
            expect(panel).to_contain_text(CHECKPOINT)
            q.click("平行未来")
            panel.get_by_role("button", name=re.compile("查看支线随访")).click()
            expect(dialog).to_contain_text(re.compile(r"0\s*/\s*90\s*天"))
            close()
            q.click("研究室")
            menu("前瞻观察")
            expect(dialog).to_contain_text(PLAN)
            close()
            q.click("医患共看")
            expect(panel).to_contain_text(NEW)
            success("persistence")
        assert [entry["step"] for entry in events] == CHECKS[args.flows], (
            "Incomplete test sequence"
        )
        assert not q.requests, "Unexpected outbound network activity"
        print(
            "LOG SUMMARY", [line.splitlines()[0][:150] for line in q.errors], flush=True
        )
    except Exception:
        print(
            "UI failed after", events[-1]["step"] if events else "startup", flush=True
        )
        try:
            visible = dialog.first if dialog.count() else panel.first
            if visible.count():
                print(visible.inner_text(timeout=1000)[:1500], flush=True)
        except PlaywrightError:
            print("No error panel available.", flush=True)
        raise


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O to keep assertions enabled.")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        description="Test the extracted Windows bundle with new synthetic data and a headless browser."
    )
    parser.add_argument(
        "--flows",
        choices=list(CHECKS),
        default="all",
        help="Run one group or all 15 checks (default)",
    )
    parser.add_argument(
        "--capture", action="store_true", help="Save a screenshot after each check"
    )
    parser.add_argument(
        "--gl",
        action="store_true",
        help="Enable WebGL and require the body canvas to mount",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=45,
        help="Seconds per action or service startup (default 45)",
    )
    parser.add_argument(
        "--artifacts",
        type=Path,
        help="Parent for a fresh run directory, outside the app (default %%TEMP%%/ALTER-EGO-acceptance)",
    )
    parser.add_argument(
        "--chromium", type=Path, help="Path to an installed Chromium executable"
    )
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("This build requires Windows.")
    if args.timeout < 1:
        parser.error("--timeout must be a positive number of seconds.")
    if args.chromium is not None and not args.chromium.is_file():
        parser.error("--chromium must point to a Chromium executable file.")
    suffix = "-gl" if args.gl else ""
    with rig(
        f"rt-{args.flows}{suffix}",
        gl=args.gl,
        chromium=args.chromium,
        artifacts=args.artifacts,
        timeout=args.timeout,
    ) as q:
        validate(q, args)
    print(f"PASS {len(CHECKS[args.flows])} checks", flush=True)
