# Windows x64 本机运行环境

启动应用只需双击根目录的 `ALTER EGO.exe`。本目录供维护者复核和重建。日常运行不从网络下载 Python、依赖、推理权重或语音模型，也不要求全局安装 Python、Node 或 uv。

## 离线自检

在项目根目录打开 PowerShell。第一条检查本版文件清单、依赖导入、语音资源、Windows DPAPI 的短数据往返，以及 5 个本地 VC 运行库的实际加载位置。第二条还会实际运行 Qwen、样例扫描件识别和语音子进程，可能需要等一会儿。二选一即可。

```powershell
.\runtime\python\python.exe -B -X utf8 .\tools\portable\verify.py
.\runtime\python\python.exe -B -X utf8 .\tools\portable\verify.py --full
```

全量自检使用合成文字、`samples/report.png` 及一秒纯音，不申请麦克风权限，不读写个人档案。若主动设置了 `ALTEGO_LLM=off`，请在允许本机推理的独立终端做全量检查。模型可能输出有关上下文长度的提示。此产品每次仅处理一段很短的原文。

运行包校验依据为 [SHA256SUMS.txt](baseline/SHA256SUMS.txt)，记录 4,781 个文件，不含清单自身。清单 SHA-256 为 `7cb71c7b8845341f7b0f6f1f22e193f0a5fe5d3f61291f25ea6db61c84efcacf`。检查的范围仅为 `runtime/python`。校验可发现解压遗漏和内容变化，不证明下载来源的真实性。复制和压缩时保留原有目录及文件，包括依赖自带的隐藏文件。

[python311._pth](baseline/python311._pth) 限定导入路径为运行目录、标准库、原生 DLL、依赖和相对路径 `apps/api`。不执行 `import site`，不加载系统或用户目录的 Python 包、虚拟环境钩子及 `PYTHONPATH`。详见 [CPython 路径初始化](https://docs.python.org/3.11/library/sys_path_init.html#pth-files)。这是专用运行环境。请在单独的开发环境中调试依赖升级。

## 从源码重建

在 Windows x64 上使用 PowerShell、Windows 自带的 `tar.exe` 和 [uv](https://docs.astral.sh/uv/getting-started/installation/)。已测试 uv 0.12.0。以下命令从项目根目录执行。联网步骤只存在于构建过程，默认将临时工作目录放在 `%TEMP%`，脚本会打印路径，不自动清理该目录。

```powershell
.\tools\portable\rebuild.ps1 -Output .\rebuild\runtime\python -Cache .\rebuild\downloads
```

使用全新目标目录。原运行环境和现有档案均不会被覆盖。若已准备好三个原始文件且机器的 uv 缓存中已包含其余锁定的 wheel，可加 `-Offline` 并选择新的输出路径。若是尚未带有运行环境的源码目录，可省略 `-Output`，目标默认为 `runtime/python`。

[rebuild.ps1](rebuild.ps1) 校验原始文件后，使用指定 CPython 建立独立虚拟环境，按 [requirements.lock](../../apps/api/requirements.lock) 安装 72 项依赖，包括 pytest。脚本将锁定文件中的 llama-cpp-python 官方 URL 替换为已校验的同一份本地 wheel。其余依赖按版本锁定，最终按本版完整运行文件清单核对。若上游撤回或重新打包某个文件，脚本可能停止并要求复核。

[build.py](build.py) 逐项核对虚拟环境版本、wheel 的 RECORD 校验值及原始 llama-cpp-python 文件。运行目录不包含虚拟环境的安装入口、缓存、本机下载地址、Tk、第三方测试数据和 OpenCV 的 FFmpeg 视频插件。许可文件及 OCR 模型保留。构建程序按实际收录的文件重新生成 RECORD。用其它脚本打包时，需同时带上模型、源码及前端静态导出。

| 构建输入 | SHA-256 |
| --- | --- |
| [python-build-standalone 3.11.15，20260728，Win64 stripped](https://github.com/astral-sh/python-build-standalone/releases/download/20260728/cpython-3.11.15%2B20260728-x86_64-pc-windows-msvc-install_only_stripped.tar.gz) | `64a804111830c5329bfc5a4d95d6cbcbb377caa2c02195101edf85d15fc53099` |
| [llama-cpp-python 0.3.19，cp311，Win64 CPU](https://github.com/abetlen/llama-cpp-python/releases/download/v0.3.19/llama_cpp_python-0.3.19-cp311-cp311-win_amd64.whl) | `6ac5093812742a5b7c6836a7507404be6c143b60aa1281644039256abbbfd12a` |
| [msvc-runtime 14.44.35112，cp311，Win64](https://files.pythonhosted.org/packages/ce/92/5a10262c2a489d5854f96d69e287923d6f720c4935dd26634deb7a5426e9/msvc_runtime-14.44.35112-cp311-cp311-win_amd64.whl) | `aba7fbe71897d25ed53fbb7f391e9f50289378a8a9ae218ba18530c663448391` |

人工重建时使用上述三个文件。解压解释器，创建干净虚拟环境，按锁定文件安装二进制依赖，并用该虚拟环境执行 `build.py --llama-wheel <路径> --msvc-wheel <路径> --output <新目录>`。自检需将 `runtime/python` 放回具有 `apps/api`、`runtime/models`、`runtime/qwen` 和 `samples` 的完整应用结构后再运行。

## 实测记录

- 在本机 Windows x64 建立第二套独立 CPython 环境，使用离线缓存重建。两个运行目录的文件清单一致，含清单共 4,782 个文件、344,105,447 字节。
- 将第二份应用放入中文目录，限制搜索路径并传入无效的环境变量 `PYTHONHOME` 和 `PYTHONPATH`，重建版本正常加载本地 DLL，完成 CPU 推理、扫描图识别及语音转写。两份运行环境均通过完整自检。
- 使用便携运行环境执行 `test_ingest.py`、`test_lm.py`、`test_protect.py` 和 `test_speech.py`，共 155 项通过。语音使用合成录音，未使用真实麦克风或真实诊疗资料。该记录仅说明本机测试条件下这些组件可用。其它 CPU、系统版本和终端管控软件可能改变结果。

## 许可与来源

- [CPython 原始许可](baseline/LICENSE.txt) 随包保留。另从同版 [完整构建档](https://github.com/astral-sh/python-build-standalone/releases/tag/20260728) 提取 Python、bzip2、libffi、OpenSSL、SQLite、liblzma 等许可，放在 [licenses](licenses)。
- Python 包的原始许可通常位于 `runtime/python/Lib/site-packages/*dist-info/licenses`、各自的 `LICENSE` 或包目录中。ONNX Runtime 的附加声明位于 `onnxruntime/ThirdPartyNotices.txt`。另见 重建后可读的 RapidOCR 模型许可 `runtime/python/Lib/site-packages/rapidocr-3.10.1.dist-info/licenses/MODEL_LICENSES.md`、[语音模型来源](../../runtime/models/speech/SOURCES.md) 和 [Qwen 模型许可](../../runtime/qwen/LICENSE)。
- [llama-cpp-python 0.3.19](https://github.com/abetlen/llama-cpp-python/releases/tag/v0.3.19) 的绑定采用 MIT 许可。对应 [llama.cpp 版本](https://github.com/ggml-org/llama.cpp/tree/c0159f9c1f874da15e94f371d136f5920b4b5335) 的 [MIT 许可](licenses/LICENSE.llama.cpp.txt) 和 [JSON 组件许可](licenses/LICENSE.jsonhpp.txt) 另附。
- 本机所需的 `vcruntime140.dll`、`vcruntime140_1.dll` 来自 CPython 发行档，`msvcp140.dll`、`msvcp140_1.dll`、`vcomp140.dll` 来自 [msvc-runtime](https://pypi.org/project/msvc-runtime/14.44.35112/) 的原始 wheel。构建时未从系统目录提取 DLL，未修改系统安装。该配置用于本机，向第三方分发前请按 重建后的随附许可 `runtime/python/Lib/site-packages/msvc_runtime-14.44.35112.dist-info/licenses/LICENSE` 和 [Microsoft 分发条款](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files?view=msvc-170) 单独确认分发权限。应用本地部署的组件需要随应用维护更新。
