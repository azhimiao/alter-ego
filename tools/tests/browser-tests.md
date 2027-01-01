# Windows 浏览器回归测试

这组检查从解压目录启动自带的 Python 服务，用无头 Chromium 操作已构建的页面。普通使用只需双击应用，无需安装测试工具。

## 三维补充场景

同一 Python 测试环境中运行 `python tools/tests/ui_anatomy.py`，可指定 `--chromium` 和 `--artifacts`。脚本在隔离演示档案中上传两张合成图，导出含骨骼的 GLB，检查重开后的外形及两种参考模板的下腹点选、各六个神经层目标、手机聚焦和静态回退。结果目录包含截图与生成的合成模型。坐标检查依赖 1440×900 默认桌面布局，请勿在执行时缩放窗口。

## 运行

在包含 `ALTER EGO.exe` 的目录打开 PowerShell。需要另备 Python 3.10 以上版本和 Playwright。已准备好测试环境时可直接运行后一组命令。下面的首次安装步骤需要联网，测试执行本身不会下载依赖，也不会修改随包 Python。

```powershell
$venv = Join-Path $env:TEMP "alter-ego-browser-tests"
py -3.11 -m venv $venv
$python = Join-Path $venv "Scripts\python.exe"
& $python -m pip install "playwright==1.66.1"
& $python -m playwright install chromium
```

```powershell
$python = Join-Path $env:TEMP "alter-ego-browser-tests\Scripts\python.exe"
& $python -B .\tools\tests\ui_roundtrip.py --gl --capture
& $python -B .\tools\tests\ui_roundtrip.py
```

第一条测试启用 WebGL 并保存各阶段截图，要求人体场景报告就绪且画布可见。第二条禁用 WebGL，重复相同业务检查。若本机已安装 Chromium，可跳过浏览器下载，把 `--chromium` 指向可信的本地可执行文件。以下示例使用曾通过完整检查的 Chromium 149 安装路径，请按实际位置替换。

```powershell
$chrome = Join-Path $env:LOCALAPPDATA "ms-playwright\chromium-1228\chrome-win64\chrome.exe"
& $python -B .\tools\tests\ui_roundtrip.py --gl --capture --chromium $chrome
```

在没有匹配浏览器的机器上遇到 `Executable doesn't exist` 时，可用同一个测试环境执行上面的浏览器安装命令，或使用 `--chromium`。版本偏差可能影响兼容性。运行较慢时可加 `--timeout 120` 增加单步等待时间。不要启用 Python 的 `-O` 优化。

## 验收内容

默认 `--flows all` 还会复查完整流程的执行顺序。只复验一组时可传 `--flows personal` 等组名，每次运行使用新的合成档案。

| 组名 | 项数 | 必须观察到的结果 |
| --- | ---: | --- |
| `story` | 5 | 本机 Qwen 提取候选片段及八个处理节点，两个通道试算与还原，提交反例后权重降低，封存内容校验，历史对话可追溯到当时记录 |
| `fork` | 2 | 三条 90 天试算支线可切换，保存 C 支线后随访从零天开始 |
| `series` | 2 | 睡眠与次日疼痛可逐日查看、缩放及查看反例，14 天前瞻观察计划可锁定 |
| `visit` | 1 | 新增和修订就诊记录后能对照第 1 版与第 2 版的原文差异 |
| `personal` | 4 | 独立档案初始为空，仅记录压力时疼痛仍缺测且不生成回路，个人档案拦截演示 CSV，切回演示档案可预览同一文件 |
| 仅完整流程 | 1 | 刷新页面后能重新找到日记、封存、随访、观察计划及就诊修订 |

## 结果与隔离

完整流程以退出码 0 和 `PASS 15 checks` 为准。出现 `Outbound attempts 0` 表示被测页面没有尝试访问本次服务以外的 HTTP 地址或建立 WebSocket。检查针对浏览器页面请求，未对整个操作系统抓包。禁用 WebGL 的一轮允许与创建 WebGL 上下文相关的预期提示。警告会保留在日志中。

每轮在 `%TEMP%\ALTER-EGO-acceptance` 下新建随机子目录，终端首行显示实际路径。可用 `--artifacts D:\test-results` 自定父目录，应用目录及其子目录不可用作输出位置。

- `events.json` 记录已完成步骤与耗时，`browser.json` 记录页面消息和被拦截请求的主机名，`service.log` 保存本次服务的错误输出。
- 使用 `--capture` 时，按检查顺序保存 PNG。若页面交互失败，脚本会尝试另存 `problem.png`。
- 测试服务仅绑定本机随机端口，独立浏览器上下文不授予设备权限。脚本覆盖子进程的 `ALTER_EGO_DATA`，在新建的 `synthetic` 目录中生成合成数据，结束时只关闭自己启动的服务和浏览器。测试目录保留以便复核，可在服务退出后手动移除该次目录。

这组检查覆盖应用内用户流程。启动器窗口、临床准确性、人体几何与点选精度、真实头显、麦克风和导出文件质量需分别验证。
