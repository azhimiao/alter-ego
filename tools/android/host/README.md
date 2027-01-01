# 在安卓手机上体验 ALTER EGO

这是 USB 连接的临时演示。手机负责界面和三维交互，电脑运行模型。手机和桌面版各自使用独立的进程与档案。此连接仅提供合成演示档案。请勿在演示中填写真实健康资料或上传个人照片。

## 第一次准备

1. 在电脑上完整解压 Windows 版。安装 Android 客户端时，请自行核对 APK 来源及签名。连接工具不会自动安装或打开手机应用。
2. 电脑需要 [Google 官方 SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools)。已有 Android Studio 的电脑通常可直接使用。查找顺序为 `ANDROID_HOME`、`ANDROID_SDK_ROOT`、`%LOCALAPPDATA%\Android\Sdk`，均在其下读取 `platform-tools\adb.exe`。使用单独下载的工具时，可以把 `ANDROID_HOME` 设为包含 `platform-tools` 目录的上一级目录。无需给其他软件配置网络调试。
3. 使用自己的可信电脑与一台安卓手机。按 [Android 官方 USB 调试说明](https://developer.android.com/tools/adb#Enabling) 在手机上启用开发者选项和 USB 调试。使用能传数据的数据线连接，解锁手机，核对电脑并确认调试授权。部分 Windows 设备可能需要[对应厂商的 USB 驱动](https://developer.android.com/studio/run/oem-usb)。请勿把调试权限授给陌生电脑。

## 每次演示

1. 双击解压目录顶层的 **连接安卓手机.cmd**。不需要打开电脑上的桌面版。保持命令窗口打开。
2. 在手机上打开安卓客户端。也可以在这台手机的浏览器地址栏输入 `http://127.0.0.1:18739/phone/`。只在这个本机地址输入窗口里的 8 位数字。配对码三分钟内有效，仅可成功使用一次，连续五次输错会结束本次配对。
3. 在分身页尝试旋转、点选和身心对话。请始终使用模拟数据。切换到其他浏览器、清除会话或再次配对时，请结束本次演示再重启。
4. **先在电脑窗口按回车键结束演示，再拔线**。按 Ctrl+C 也可结束。之后关闭手机上的 USB 调试，按需撤销电脑的调试授权。关闭手机页面本身不会主动关闭电脑进程。

## 本机连接和档案边界

- 桌面版 `ALTER EGO.exe` 的地址、授权和档案均不用于手机演示。辅助程序新建临时目录，开设只监听电脑 `127.0.0.1` 随机端口的服务。手机侧固定端口为 18739，无需把 Windows 服务发布到局域网。临时服务只开放演示档案，拒绝个人档案、常规启动票据登录和生成共享链接。配对会话凭据通过 HttpOnly Cookie 传递，页面链接中没有持有人凭据。
- 连接工具按照 [ADB 命令手册](https://android.googlesource.com/platform/packages/modules/adb/+/refs/heads/main/docs/user/adb.1.md) 用 USB 选择器确认唯一手机，锁定其连接编号，再用 `reverse --no-rebind` 映射至本次临时服务。工作原理参见 [Chrome 的 USB 本地服务说明](https://developer.chrome.com/docs/devtools/remote-debugging/local-server)。工具不会主动发起无线配对、覆盖已有映射、清除其他端口或终止系统的 ADB 服务。
- 本机地址和 USB 调试不提供设备独占保证。请在可信设备上使用。运行期间不要改动转发规则。遇到已有 18739 转发，工具会停止。请先正常关闭之前的演示窗口，或通过原有程序结束其转发，再重新连接。
- 服务定期检查 USB 连接。正常结束时会核对原设备、连接编号和端口，再移除本次映射并清除临时档案。拔线、断电、强制结束或文件被占用可能使清理无法完成。手机内已保存的文件、浏览器站点数据和自行导出的内容不在清理范围内。再次启动会创建新档案。
- 这是需要电脑服务和 USB 连接的体验版。没有对接桌面个人档案或线上同步。真实安卓设备的 USB 驱动、WebView、触控和麦克风仍需实机核验。

## 独立测试

在解压根目录运行以下命令。测试使用临时档案、模拟设备结果和 FastAPI TestClient，禁止启动外部进程，不会访问真实手机和模拟器。

```powershell
.\runtime\python\python.exe -B -X utf8 -m pytest -q -p no:cacheprovider .\apps\api\tests\test_phone_host.py
```
