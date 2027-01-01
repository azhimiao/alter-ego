# ALTER EGO · Android USB 伴侣

客户端自有代码和编译版本只授权非商业使用。请保留[非商业许可](../../../LICENSE)和[适用声明](../../../NOTICE.md)。

手机展示分身、图谱与身心助手界面，电脑负责模型与临时演示档案。**请用模拟资料体验**。APK 不包含识别模型、个人档案、医院连接或可在手机离线独立运行的推理引擎。手机与电脑保持 USB 连接才可继续使用。

## 使用

1. 手动安装由你信任来源提供的 `ALTER-EGO-Android.apk`。最低 Android 9，建议更新 Android 系统 WebView 并启用 WebGL 2。安装包仅有约 41 KB，网页与图谱由电脑按需提供。
2. 按[电脑端说明](../host/README.md)准备官方 Platform-Tools，用 USB 数据线连接自己的电脑，只授权信任的设备。运行电脑端 `连接安卓手机.cmd`，保留显示配对码的窗口。
3. 点手机的蓝色双环图标，核对配对页后，输入电脑刚显示的 8 位数字。程序只连接固定的手机回环地址 `http://127.0.0.1:18739/phone/`。支持系统返回。手机弹出软键盘时调整可视区域。
4. 完成后在电脑端按回车结束，再拔下数据线。关闭 USB 调试并按需撤销调试授权。退出手机应用不会自动关闭电脑程序。若应用已退出、连接中断或原配对码用过，重启电脑端手机演示，使用新配对码。

## 权限和边界

- Android 清单声明网络访问和录音。麦克风只在用户发起网页语音输入后处理授权，不授权仍可打字。首次使用系统授权，已有系统权限时再次请求用户确认。录音需交由已连接的电脑转成文字，不能当成求助通道。参考 [Android WebView 麦克风授权](https://developer.android.com/reference/android/webkit/PermissionRequest)。
- 使用系统文档选择器读取用户选定的单个本机文档，校验临时授权、文档地址、扩展名和大小，不申请读取整个相册、相机或文件管理权限。照片和 PDF 最大 20 MiB，CSV 和 TSV 最大 32 MiB，JSON 最大 12 MiB，XML 和 ZIP 最大 64 MiB。文件提供程序必须能报告大小。具体导入格式和内容由电脑端校验。参考 [WebChromeClient 文件选择](https://developer.android.com/reference/android/webkit/WebChromeClient) 和 [Android 文件访问建议](https://developer.android.com/privacy-and-security/risks/webview-unsafe-file-inclusion)。
- 禁用 JavaScript 原生桥接、外部页面跳转、调试、混合内容、直接文件与内容地址访问、第三方 Cookie、网页通用下载和系统备份。保留运行本应用所需的 JavaScript 与临时页面存储。冷启动会尝试清空 WebView 的 Cookie 和网页存储并要求重新配对。不要把这些措施理解为对设备或系统缓存的安全擦除保证。原生窗口设置了防截屏标志，投影、截屏和录屏建议使用电脑端。
- 主页面只接受固定地址的配对页或应用主页。客户端没有接收外部 URL 或登录信息的深链。自带[网络配置](res/xml/loopback.xml)只为回环地址允许明文 HTTP，并在 [WebViewClient](https://developer.android.com/reference/android/webkit/WebViewClient) 中筛选端口和来源。WebView 的拦截回调不覆盖每种内联资源或每次重定向，仍须使用项目自带的受信任服务和它发送的内容安全策略。参见 [Android 网络安全配置](https://developer.android.com/privacy-and-security/security-config)。
- 此演示使用本机回环 HTTP 与 USB 转发，没有独立的手机服务端证书认证。请在可信手机和电脑上使用，电脑未显示新配对码时不要输入旧码。请勿使用公共调试环境、未知转发或真实敏感资料。实际可用的功能由电脑端临时演示服务控制。医疗分享、个人档案、打印、外部文献、下载、完整导出和沉浸式头显体验请使用电脑端。
- 此包是本地开发签名的演示版本，未提交应用商店。签名私钥与密码不随源码或应用提供。自行重新构建会生成不同签名，不能直接覆盖安装原包。生产分发需要独立的正式签名及发布流程。

## 构建

在 Windows x64 环境安装 JDK 21、Android SDK Platform 36 和 Build-Tools 35.0.0。项目提供 Python 3.11，脚本使用标准库。打开 Windows 应用根目录运行下列命令。输出文件必须是尚不存在的新名称，私有工作目录应位于应用发行目录之外。

```powershell
.\runtime\python\python.exe -B -X utf8 .\tools\android\client\build.py --work ..\android-work --output ..\ALTER-EGO-Android-local.apk
```

默认从 `JAVA_HOME`、`ANDROID_HOME` 或用户 Android SDK 目录读取工具。可用 `--jdk`、`--sdk` 和 `--tools` 明确路径或工具版本。构建期间不使用 Gradle，不下载依赖，不访问设备，不操作 ADB。脚本执行资源打包、Java 编译、JVM 策略测试、DEX 编译、ZIP 对齐、临时签名与校验。每次构建只在指定工作目录新建一个开发签名密钥，随机密码不写入文件。参见 [Android 命令行构建与签名](https://developer.android.com/build/building-cmdline)。

## 交付件核对

- 发行 APK 的包名为 `cn.alterego.companion`，版本 1.0，最低 API 28，目标 API 36。
- 文件 SHA-256 为 `71d35eecf80eb0d38952e63d993cdc7c2d36daf5cd00f047cfa1001a88b67c6b`。
- 本次签名证书 SHA-256 为 `22ce7a4f64660244679809ac939f56b591a57aeee22764386a379fdbf3220786`。
- 38 项 Java 策略断言、APK 内部 CRC、应用入口、权限清单、ZIP 对齐及签名检查通过。已单独检查成品中的网络配置、双环图标资源和键盘适配标记。随后已在 Android 14 模拟器完成[安装与交互联调](../../../docs/Android/验收记录.md)。手机上的 USB 配对、键盘、文档提供者、音频授权、系统返回、WebGL 性能和安全区行为仍需在实际设备上验证。
