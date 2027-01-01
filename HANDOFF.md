# ALTER EGO 项目交接

**交接基线为 2027 年 1 月 1 日的移动交互预览版，Git 标签 `v1.0.1-preview`。** Windows 启动器文件版本为 1.0.1.0。应用和 Android 包仍显示 1.0。三个标识分别指交接快照、启动器补丁和应用版本。

交付的是可在 Windows 本地运行的研究原型。主流程已打通。当前最值得继续验证的是实体手机的交互与稳定性、人体轮廓和关节的外部精度、心理线索提取质量和研究设计。尚无临床有效性、真人识别精度或整机移动端离线推理结论。

## 使用与发布权限

本项目自有软件按[非商业使用许可](LICENSE)公开源码，禁止商业运营、收费部署和集成到商业产品。交接原版或修改版时保留许可、[第三方声明](NOTICE.md)和上游署名。公开 GitHub 仓库与本机交接包都遵循这些边界。

## 接手第一天

1. 优先使用完整解压的离线交接包，进入 `ALTER-EGO-Mobile`，双击 `ALTER EGO.exe`。如果只有公开仓库，请按 [README](README.md) 完成首次准备。用新的演示档案，不要覆盖现有的 `data/`。
2. 选择「演示档案 → 设置 → 手机预览」。依次试一下「探索 → 神经通路 → 结构目录 → 左杏仁核 → 单独显示」。确认旋转、复位和返回可用。
3. 用「身心助手」说「今天开会时有点紧张，左肩发紧」。第一次先取消整理，确认日记数量没变。第二次主动开启身体记录，核对睡眠读数来源。勾选需要留下的文字，按需自评，确认日记。检查左肩位置和身心回路，试一次反例。手机「更多 → 记录感受」与桌面快捷输入会直接提交自述。
4. 用 `samples/` 的合成资料演练导入预览、数值覆盖提示、封存、时间支线和医患共看。检查撤销后只读链接失效，打印及已导出的副本仍需自行保管。
5. 接着跑下方测试。交接后首次修改建议只做一件可复验的事，例如在一台实体安卓设备记录配对、软键盘和图层切换的结果。

## 当前状态

| 模块 | 本版已经可以做什么 | 待解决或核验 |
| --- | --- | --- |
| Windows 启动器 | 自动拉起本机服务和浏览器。处理端口占用、重复启动、托盘和退出。已修复同 DPI 重入后字体提前释放导致的启动闪退 | EXE 未商业签名。首次在不同 Windows 环境验证 SmartScreen、默认浏览器和高分屏 |
| 三维人体 | 162 个主图谱条目、77 个神经条目、96 个补充条目，合计 335。女模板可用 334、男模板 328。支持搜索、图层、单独显示、剖切、关节动作和 GLB 导出 | 27 项为镜像示意。右桡神经干仍有缺项。光点仅标示候选区域。手指、腋下和肘部有近似形变 |
| 首屏与手机交互 | 体表首批 GLB 约 1.32 MB，较原先的整套首批三维资源减少约 91%。手机常驻三个主入口，二级页按需打开 | 文件体积变化不能换算为帧率或首帧耗时。需在不同显存、屏幕和 WebView 条件下测量 |
| 照片与分身 | 着装正面宽度、可选侧面厚度，七处截面比例，有 47 个控制骨和呼吸形变。拟合保留外观，解剖视图恢复参考比例 | 未重建个人内脏、身份面容、精确骨长。人脸实验为独立评估，未并入应用，路线待确认 |
| 支持性对话 | 三种模式，临时对话、身体数据开关、原话选择和编辑、可选自评、日记确认、身体定位和反例核对。危机话语优先进入安全提示 | 本机规则与小模型存在漏检、误判和重复。没有持续危机监测、自动求助或诊断能力 |
| 资料与研究 | 180 天合成演示，CSV、JSON、Apple 健康、PDF 和扫描件导入。30 篇文献，个人时序对照、前瞻观察、检查点和三种未来情景 | 没有医院接口或自动穿戴同步。14 天和 90 天是试算窗口，未进行真实长期随访验证 |
| Android 与 VR | 电脑手机预览，Android 9+ 客户端，USB 临时演示。提供 WebXR 实验路径 | 手机需要 Windows 主机，无独立移动推理、无 iOS 客户端。实体手机、真实 USB 插拔、真人麦克风与实际头显尚未验收 |

## 架构和数据流

| 要修改的内容 | 首先看这里 |
| --- | --- |
| 启动、进程管理、端口和首次访问 | [C# 启动器](tools/launcher/README.md)、[服务入口](apps/api/launch.py)、[FastAPI 路由](apps/api/app/main.py) |
| 手机导航、触摸、视口和弹层 | [工作台](apps/web/src/app/page.tsx)、[手机控件](apps/web/src/components/mobile)、[手机菜单样式](apps/web/src/app/phone.css)、[二级页样式](apps/web/src/app/phoneSheets.css) |
| 三维渲染和定位 | [场景](apps/web/src/components/scene)、[图谱索引](apps/web/src/lib/atlas.ts)、[共享目录](packages/shared-schema)、[空间标定](docs/解剖资产与空间标定.md) |
| 照片、导入、报告和语音 | [轮廓拟合](apps/api/app/scan.py)、[资料组件](apps/web/src/components/data)、[解析模块](apps/api/app/ingest)、[语音](apps/api/app/speech.py) |
| 助手与日记 | [对话界面](apps/web/src/components/assistant)、[支持性对话](apps/api/app/agents/companion.py)、[本地模型](apps/api/app/agents/lm.py)、[自述解析](apps/api/app/agents/perceptor.py) |
| 研究与解释 | [八节点编排](apps/api/app/agents/orchestrator.py)、[统计](apps/api/app/agents/statistics.py)、[前瞻协议](apps/api/app/agents/protocol.py)、[模拟](apps/api/app/agents/simulator.py)、[文献库](packages/shared-schema/research.json) |
| 档案、加密和共看 | [存储](apps/api/app/repository.py)、[数据保护](apps/api/app/protect.py)、[就诊审计](apps/api/app/agents/clinical_audit.py)、[共看规则](docs/医患共看与复核规则.md) |
| 安卓配对 | [Android 客户端](tools/android/client/README.md)、[临时主机](tools/android/host/README.md)、[配对页](apps/web/src/app/phone/page.tsx) |

### 接口约定

- 启动器通过重定向管道启动随包 Python，默认只监听 `127.0.0.1:17837`，被占用时选其他端口。浏览器用一次性票据换取会话。勿转发启动链接。若页面锁定，回到启动器选择「打开浏览器」。
- 对话路径为 `POST /api/{name}/companion/turn`，本轮默认不查询身体档案。开启后最多采用近七天内各项最新睡眠、心率、HRV、步数，需显示日期来源。前端最多暂存 40 轮，后端每次最多参考 8 轮。刷新、清空或切换档案会移除临时对话。
- 只有显式确认才调用 `POST /api/{name}/companion/note`，提交所选文本、同意标记及档案版本。自述进入会话流程。缺少明确自述的随笔保留原文，不参加症状证据匹配。数值进入指标表需要另行确认。版本冲突需刷新后复核。
- LangGraph 中感知后并行运行身体、心理线索与就诊审计。两类线索汇入批评、耦合和情景模拟节点，再与审计结果一同进入导演节点。模型不直接写档。候选解释、机制、自述和读数须分别标注。
- SQLite 默认位置为 `data/alter-ego.sqlite3`。Windows DPAPI 依赖当前用户。复制到新机器不能保证解密。迁移请先读[数据保护与迁移](docs/本地数据保护.md)。个人数据、密钥和签名材料不得提交。
- 安卓联机使用独立临时档案和一次性配对码，手机回环端口为 18739。只用合成资料。结束时在电脑主机按回车。桌面手机预览与电脑共用同一档案，两者的数据边界不同。

## 验收证据

另在独立路径用已核验的上游缓存重建锁定依赖，完成 TypeScript、静态页面构建、4,781 项运行文件校验、Qwen CPU 推理、合成报告 OCR、语音子进程自检与 22 个手机浏览器步骤。未模拟所有地区的首次联网下载条件。

| 检查 | 已有结果和证据 |
| --- | --- |
| API 与业务 | 交接时在独立临时档案及合成普通话样例下重跑，[904 项与 18 项子测试通过](docs/evidence/pytest.txt)。早期桌面文档的 780 项是较早批次，不能相加 |
| 触摸与桌面 | [22 个手机步骤](docs/evidence/touch.json)覆盖 6 个视口，触摸、下腹点选、分层返回、授权、确认写入与神经按需加载通过。另有桌面 15 步、男女图谱及无 WebGL 回退记录，见[验收脚本](tools/tests/browser-tests.md) |
| Android | [Android 14 模拟器记录](docs/Android/验收记录.md)与[原始结果](docs/Android/emulator-final.json)。使用宿主 GPU，系统键盘实际弹出，腹部、下腹部、盆腔点选均通过。软件渲染曾退出 |
| 启动器 | 旧版在同 DPI 重绘可复现崩溃。修复版按 DPI 缓存字体，控件销毁后才释放。[210 组，共 2,100 次重绘及 2,100 次字体检查](docs/evidence/launcher.txt)零错误，另验证了实际可见窗口和浏览器启动 |
| 本地完整包 | 原始 `ALTER-EGO-Mobile-Windows.zip` 为 927,496,180 字节，5,266 项 CRC 和逐文件 SHA-256 与发布目录一致。SHA-256 为 `66e6fe4de7bc3ec26bd2a249689a4875645d9444867a80f325c4ee1738aee3a0`。这是原离线运行包的哈希，与交接外包和 GitHub 版不同 |

### 最短复验命令

以下命令从已准备好环境的 Windows 根目录执行。测试使用独立临时档案，结束后关闭这一个终端。开启前先确认可用空间。

```powershell
$env:ALTER_EGO_DATA = Join-Path $env:TEMP ('ae-test-' + [guid]::NewGuid().ToString('N'))
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = '1'
.\runtime\python\python.exe -B -X utf8 .\tools\portable\verify.py --full
.\runtime\python\python.exe -B -X utf8 -m pytest -p no:cacheprovider --tb=short -q -rs .\apps\api\tests
& .\tools\launcher\tests\check.ps1
```

需要复现额外的语音断言时，按[离线语音](docs/离线语音.md)生成 16 kHz 单声道中文合成 WAV，并在运行 pytest 前设置 `ALTER_EGO_SPEECH_TEST_WAV` 指向它。没有这个变量时语音解码测试使用纯音。浏览器验收使用单独的 Python 和 Playwright 环境，按[浏览器测试说明](tools/tests/browser-tests.md)准备。可补跑 `python tools/tests/ui_mobile.py --capture` 与 `python tools/tests/ui_anatomy.py`。所有输出放在项目外。

## 发布、恢复和下一轮

- 交接资料中的离线运行目录是本次验收的基线。公开仓库另含准备脚本、测试证据、权利说明与构建校正。重建会改变时间戳、前端导出、EXE 和签名，应用级验证优先于强求压缩包哈希相同。
- Windows 终端复验建议使用短路径。若已有其他版本同时运行，优先在不同浏览器配置中访问，避免本机同名会话互相干扰。服务端与浏览器一起退出后再换版本。
- 公开包按[分发说明](NOTICE.md)省去本机 Python 二进制目录和 639 MB 的 Qwen 权重。源码中保留锁定清单、模型来源、校验值和准备脚本。脚本 `scripts/package.py` 生成的是本机离线打包件，未经检查不得自动上传到公开 Releases。
- 后续建议先做两台不同性能手机的真机验收，并建立高风险话语、否定、代述、假设和混合日期的独立盲评集。在伦理、授权和脱敏流程到位前只用合成样例。再评估人像路线是否进入独立开发分支，先检验不同视角、关节、显存和拾取误差。
