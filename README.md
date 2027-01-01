# ALTER EGO · 身心研究工作台

> **仅限非商业使用 · Noncommercial use only**
> 自有软件允许非商业学习、研究、修改与免费分发，禁止用于商业产品、收费服务和营利性运营。请阅读[非商业使用许可](LICENSE)与[第三方声明](NOTICE.md)。本项目公开源码，采用自定义非商业许可。

在三维参考人体上定位自己的感受，回看当时的心情、睡眠和活动记录，再用接下来的观察检验自己的猜想。工作台在 Windows 本机运行，附带独立的 180 天合成演示档案。

**当前版本为移动交互预览版。** 支持桌面、手机布局和 Android USB 联机演示。尚未经过临床验证，不能用于诊断、治疗或应急处置。

[下载预览版](https://github.com/azhimiao/alter-ego/releases/tag/v1.0.1-preview) · [交接说明](HANDOFF.md) · [上手指南](docs/移动版与身心助手.md) · [研究局限](docs/研究依据与局限.md) · [资源与许可](NOTICE.md)

![合成演示档案下的三维分身和观察面板](docs/screenshots/16-电脑端.png)

## 用一次对话试试

1. 选择 **演示档案**，打开 **身心助手**，点「一起梳理」。可以试说「今天和领导谈完，我很委屈，左肩也一直发紧」。
2. 点「在分身上看左肩部」，核对左右和位置。若只说「肩膀」，两处光点表示尚未指定左右。
3. 在对话设置里主动开启「结合身体记录」，询问最近的睡眠。展开读数，核对来源和日期。聊天不会自动写入日记。
4. 选择「整理记录」，删掉不想保留的原话，可选填压力和心情分数。确认后打开「身心回路」，检查解释和反例。指标入表另有一次确认。

![手机布局实测。分身大厅、身心助手、情境与体感、确认原话](docs/screenshots/00-手机界面总览.png)

## Windows 首次运行

使用 Windows 10 或 11 x64、.NET Framework 4.8 和支持 WebGL 2 的浏览器。建议将文件放到短且可写的独立路径，例如 `D:\AlterEgo`。请勿覆盖已有档案。

| 拿到的文件 | 第一步 |
| --- | --- |
| 本地离线交接包，已有 `runtime/python/python.exe` 与前端导出 | 完整解压，双击 `ALTER EGO.exe`。无需安装开发工具 |
| GitHub Release 的 `ALTER-EGO-Windows-Setup.zip` | 已含前端导出。准备 [uv](https://docs.astral.sh/uv/getting-started/installation/)、tar.exe 和允许运行本地脚本的 PowerShell，推荐 PowerShell 7。首次联网运行 `Prepare-Windows.cmd` |
| Git 克隆或 GitHub 自动生成的 Source code | 在上述工具之外准备 Node.js 20.11 以上和 npm。首次联网运行 `Prepare-Windows.cmd`，将同时安装前端依赖、检查类型并构建页面 |

首次准备会从上游获取 Qwen3 权重、Python 及锁定依赖，并在本机校验。请预留下载和构建空间。不要将下载中断或校验未通过的文件改名冒充已完成的模型。准备成功后日常双击 **ALTER EGO.exe**。页面会自动打开。运行期间保留启动器或缩小到托盘。退出选「停止并退出」。

也可在 PowerShell 7 中执行以下命令。准备脚本不会修改系统脚本策略。若当前策略不允许运行脚本，请使用符合本机管理要求的环境。

```powershell
git clone https://github.com/azhimiao/alter-ego.git
Set-Location alter-ego
pwsh -NoProfile -File .\scripts\prepare-windows.ps1
& '.\ALTER EGO.exe'
```

若网络无法直连模型站，可将 [Qwen 官方 GGUF](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/blob/main/Qwen3-0.6B-Q8_0.gguf) 保存至单独位置，再向准备脚本传入 `-QwenFile <文件路径>`。脚本会核对文件大小和 SHA-256。其他依赖的离线缓存见[运行环境说明](tools/portable/README.md)。

## 功能与边界

| 入口 | 可以做什么 | 使用限制 |
| --- | --- | --- |
| 探索分身 | 搜索、分层、剖切、单独显示、翻面和[关节动作](docs/关节动作.md) | 男女参考图谱包含镜像教学示意，个体内部解剖未重建 |
| [照片建模](docs/照片轮廓拟合.md) | 正面照拟合七处着装宽度，可补侧面厚度。支持试用合成样例、预览和 GLB 导出 | 不还原脸部身份，没有真人扫描误差评估 |
| [身心助手](docs/身心对话方法.md) | 多轮倾听、整理、行动建议。授权后对照近七天睡眠、心率、HRV 与步数 | 规则提取原话，本地 Qwen3 在适用轮次选择候选回应。识别可能出错 |
| [身心回路与研究室](docs/单人时序方法.md) | 查阅 30 篇文献、核对反例、做个人时序对照与前瞻观察 | 解释权重和个人相关不能证明因果 |
| [时间支线](docs/平行支线与回测.md) | 封存、历史对照、三种情景及 14 天和 90 天窗口 | 情景用于比较假设，不能预测个人病程 |
| [资料](docs/数据导入说明.md)与[医患共看](docs/医患共看与复核规则.md) | 导入合成样例、OCR、就诊版本、医生摘要与限时只读链接 | 分享限本机，未连接医院系统。已导出的文件无法远程撤回 |

### 手机和 Android

桌面右上角「设置 → 手机预览」与桌面共用当前档案。手机首页仅常驻探索、身心助手和更多三个主入口。其余操作按需展开。

[Android 客户端](tools/android/client/README.md)为自签名演示包，要求 Android 9 以上、可信 Windows 电脑、USB 调试和 Platform-Tools。按[连接指南](tools/android/host/README.md)运行「连接安卓手机.cmd」，输入电脑显示的 8 位配对码。仅使用独立临时合成档案，禁止输入真实个人健康资料。结束时在电脑按回车，再拔线。

## 开发与验证

- [交接说明](HANDOFF.md)列出源码入口、验收范围、已知问题及接手顺序。
- 环境准备后，页面改动在根目录运行 `npm ci`、`npm run typecheck`、`npm run build`。启动器改动运行 `tools\launcher\build.cmd`。重建前先退出当前项目的服务。
- 默认数据库位于 `data/alter-ego.sqlite3`。个人档案使用 Windows 当前账户保护。不要上传数据库、照片、导出、启动链接、签名密钥或诊疗信息。详见[本地数据与迁移](docs/本地数据保护.md)。
- 解剖模型及改作保留[上游署名](apps/web/public/models/ATTRIBUTION.md)和[模型许可](apps/web/public/models/LICENSE-MODELS.md)。源码和第三方资产适用各自的权利说明。
