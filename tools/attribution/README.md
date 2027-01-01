# 前端第三方声明的重建与核查

[依赖与署名索引](../../docs/前端依赖许可.md)和[许可文本](../../docs/前端依赖许可.txt)已经随项目提供。使用软件无需另装 Node.js。

## 检查一次构建

在 Windows x64 的独立源码目录准备好根目录 `package-lock.json` 对应的完整 npm 安装，保留开发依赖和当前平台可选依赖。本次核查使用 Node.js 20.11.0 与 npm 10.2.4。以下命令从项目根目录运行。

```powershell
node tools/attribution/build.mjs --check
node tools/attribution/build.mjs --check --out apps/web/out
```

第一条在内存中重建文档并比对，第二条同时核查静态导出的字体字节和原生构建文件名。没有生成过静态导出时只运行第一条。可用 `--install` 指向另一个含相同锁文件和 `node_modules` 的构建根目录，程序会先比对锁文件。

## 更新随附声明

依赖或字体发生变化时，先核对安装包的名称、版本、许可、内嵌库及字体来源，再运行生成命令。写入范围为本项目 `docs/前端依赖许可.md` 和 `docs/前端依赖许可.txt`。

```powershell
node tools/attribution/build.mjs
node tools/attribution/build.mjs --check --out apps/web/out
```

- 工具仅使用 Node.js 内置模块，读取安装包中的元数据和文本。它不会联网、安装或执行依赖脚本。
- 以 npm 锁文件第 3 版中的安装位置为准。跳过项目工作区软链接，嵌套的 npm 依赖按各自记录扫描。缺少必需包、版本不符，或包内没有许可正文且尚未补录时，程序会报错。
- 按包内相对路径搜集许可、版权、作者、公告和免责文件，补录预编译 sharp 的第三方声明。相同文本在规范化行尾后共用一个编号，按编号或包名可查找。输出为 UTF-8 和 LF，不写入本机路径或生成日期。
- 上游包缺少根许可时，补充来源与判断见索引。Three.js 的解码器、React Three Fiber 的协调器和 Next.js 的兼容包来自内嵌代码。新版本可能更换其来源，更新时需人工检查。工具没有尝试从压缩 JavaScript 反推全部依赖关系，也不下载本次未安装的平台可选包。
- `--out` 比对导出字体与 Sora 源文件的 SHA-256，检查是否存在常见原生库文件名。编译输出包含其他字体时，请先补充来源和许可，再调整核查规则。
