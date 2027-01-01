using System;
using System.ComponentModel;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;

namespace AlterEgo
{
    internal enum Phase { Checking, Starting, Opening, Online, BrowserError, Stopping, Failed }

    // Only fixed text and numeric codes reach diagnostics. In particular, never log
    // the child's output, exception messages, browser arguments or environment.
    internal sealed class Problem
    {
        internal readonly string Title, Hint, Code;

        internal Problem(string title, string hint, string code)
        {
            Title = title;
            Hint = hint;
            Code = code;
        }

        internal static Problem SystemError(string title, string hint, string step, Exception exception)
        {
            Win32Exception win = exception as Win32Exception;
            int code = win == null ? exception.HResult : win.NativeErrorCode;
            return new Problem(title, hint, step + " · 0x" + code.ToString("X8", CultureInfo.InvariantCulture));
        }

        internal string Report(string root)
        {
            string row = DateTimeOffset.Now.ToString("yyyy-MM-dd HH:mm:ss zzz", CultureInfo.InvariantCulture)
                + "    " + Code + Environment.NewLine + Title + "　" + Hint + Environment.NewLine;
            try
            {
                string data = Environment.GetEnvironmentVariable("ALTER_EGO_DATA");
                if (String.IsNullOrWhiteSpace(data)) data = "data";
                string folder = Path.GetFullPath(Path.Combine(root, data, "logs"));
                string path = Path.Combine(folder, "launcher.log");
                Directory.CreateDirectory(folder);
                FileInfo file = new FileInfo(path);
                if (file.Exists && file.Length > 256 * 1024)
                    File.WriteAllText(path, row, Encoding.UTF8);
                else
                    File.AppendAllText(path, row, Encoding.UTF8);
                return row + "诊断文件　" + path;
            }
            catch (Exception)
            {
                return row + "当前目录无法写入日志。可直接复制这段诊断信息。";
            }
        }
    }

    // Access from the UI synchronization context, except for process events.
    // Each instance owns exactly one interpreter and one pair of command pipes.
    internal sealed class ManagedService
    {
        private static readonly Regex ReadyLine = new Regex(
            @"\AREADY (http://127\.0\.0\.1:([1-9][0-9]{0,4})/#start=[A-Za-z0-9_~.-]{1,1024}={0,2})\z",
            RegexOptions.CultureInvariant);
        private readonly string root;
        private readonly Action<string> browser;
        private readonly Action<Phase, Problem> update;
        private readonly TaskCompletionSource<bool> stopping = Signal();
        private readonly TaskCompletionSource<bool> exited = Signal();
        private readonly TaskCompletionSource<bool> errorDrained = Signal();
        private TaskCompletionSource<bool> open = Signal();
        private readonly Process child = new Process();
        private IDisposable job;
        private volatile Problem childFailure;
        private bool started, sentStop;
        private readonly int initialMs, reopenMs, stopMs;
        private readonly UTF8Encoding utf8 = new UTF8Encoding(false);

        private static TaskCompletionSource<bool> Signal()
        {
            return new TaskCompletionSource<bool>(TaskCreationOptions.RunContinuationsAsynchronously);
        }

        internal ManagedService(string root, Action<string> browser, Action<Phase, Problem> update,
            int initialMs = 180000, int reopenMs = 20000, int stopMs = 35000)
        {
            this.root = root;
            this.browser = browser;
            this.update = update;
            this.initialMs = initialMs;
            this.reopenMs = reopenMs;
            this.stopMs = stopMs;
        }

        internal void Open() { open.TrySetResult(true); }

        internal void Stop()
        {
            stopping.TrySetResult(true);
            SendStop();
        }

        internal static bool TryLocalUrl(string line, out string url)
        {
            url = null;
            if (line == null || line.Length > 1100) return false;
            Match match = ReadyLine.Match(line);
            int port;
            if (!match.Success || !Int32.TryParse(match.Groups[2].Value, NumberStyles.None,
                CultureInfo.InvariantCulture, out port) || port > 65535) return false;
            url = match.Groups[1].Value;
            return true;
        }

        internal static void OpenInDefaultBrowser(string url)
        {
            string validated;
            if (!TryLocalUrl("READY " + url, out validated))
                throw new ArgumentException("仅支持本机启动地址。");
            // The shell handles the URL directly. No command interpreter, shortcut or temp file.
            using (Process handler = Process.Start(new ProcessStartInfo(validated)
                { UseShellExecute = true, ErrorDialog = false })) { }
        }

        private void ObserveError(object sender, DataReceivedEventArgs e)
        {
            string line = e.Data;
            if (line == null) { errorDrained.TrySetResult(true); return; }
            if (line.Length == 0) return;
            if (line.StartsWith("ModuleNotFoundError:", StringComparison.Ordinal) ||
                line.StartsWith("ImportError:", StringComparison.Ordinal))
                childFailure = new Problem("缺少运行组件", "请将完整应用包解压到同一文件夹后重试。", "E11 · 导入组件");
            else if (line.StartsWith("PermissionError:", StringComparison.Ordinal) ||
                line.Contains("unable to open database file") || line.Contains("readonly database"))
                childFailure = new Problem("无法读写本机文件", "请将应用移到当前账户可读写的文件夹后重试。", "E12 · 文件访问");
            else if (line.StartsWith("FileNotFoundError:", StringComparison.Ordinal))
                childFailure = new Problem("应用文件不完整", "请检查页面和运行组件是否已完整解压。", "E13 · 文件缺失");
            else if (line.StartsWith("OSError: 无法在本机启动服务", StringComparison.Ordinal))
                childFailure = new Problem("本机端口不可用", "请检查本机网络设置后重试。", "E14 · 绑定端口");
        }

        private Problem CheckAndStart()
        {
            string python = Path.Combine(root, "runtime", "python", "python.exe");
            string script = Path.Combine(root, "apps", "api", "launch.py");
            if (!File.Exists(python))
                return new Problem("缺少运行组件", "请完整解压应用包，再从应用文件夹启动。", @"E01 · 缺少 runtime\python\python.exe");
            if (!File.Exists(script))
                return new Problem("缺少启动文件", "请确认启动器与 apps 文件夹在同一目录。", @"E02 · 缺少 apps\api\launch.py");
            ProcessStartInfo info = new ProcessStartInfo(python, "-B -u \"" + script + "\" --managed")
            {
                WorkingDirectory = root,
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardInput = true,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                StandardOutputEncoding = utf8,
                StandardErrorEncoding = utf8
            };
            info.EnvironmentVariables.Remove("PYTHONHOME");
            info.EnvironmentVariables.Remove("PYTHONPATH");
            info.EnvironmentVariables["PYTHONNOUSERSITE"] = "1";
            info.EnvironmentVariables["PYTHONUTF8"] = "1";
            info.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
            child.StartInfo = info;
            child.Exited += delegate { exited.TrySetResult(true); };
            child.ErrorDataReceived += ObserveError;
            child.EnableRaisingEvents = true;
            if (!child.Start()) return new Problem("无法启动运行组件", "请检查应用文件是否可用。", "E03 · 创建进程");
            job = ChildJob.Attach(child);
            return null;
        }

        internal async Task<Problem> RunAsync()
        {
            Problem failure;
            try
            {
                update(Phase.Checking, null);
                failure = await Task.Run(() => CheckAndStart());
                if (failure == null)
                {
                    started = true;
                    child.BeginErrorReadLine();
                    failure = await ListenAsync();
                }
            }
            catch (Exception ex)
            {
                failure = Problem.SystemError(started ? "本机服务连接中断" : "无法启动运行组件",
                    "请检查应用是否已完整解压，再重新启动。", started ? "E05 · 进程通信" : "E04 · 启动进程", ex);
            }

            if (started)
            {
                if (!exited.Task.IsCompleted) update(Phase.Stopping, null);
                SendStop();
                if (await Task.WhenAny(exited.Task, Task.Delay(stopMs)) != exited.Task)
                {
                    // Only this exact child may be stopped, and only after the normal
                    // shutdown grace period has passed. Never look up processes by name.
                    try { if (!child.HasExited) child.Kill(); }
                    catch (InvalidOperationException) { }
                    catch (Win32Exception) { }
                    if (job != null) job.Dispose();
                    await exited.Task;
                }
                started = false;
                if (job != null) job.Dispose();
                if (!stopping.Task.IsCompleted && failure != null)
                {
                    await Task.WhenAny(errorDrained.Task, Task.Delay(400));
                    if (childFailure != null) failure = childFailure;
                }
            }
            child.Dispose();
            return stopping.Task.IsCompleted ? null : failure;
        }

        private void Send(string command)
        {
            // The parent has no console. Do not rely on its OEM code page or emit a BOM.
            byte[] bytes = utf8.GetBytes(command + "\n");
            Stream input = child.StandardInput.BaseStream;
            input.Write(bytes, 0, bytes.Length);
            input.Flush();
        }

        private void SendStop()
        {
            if (!started || sentStop) return;
            sentStop = true;
            try { Send("STOP"); }
            catch (IOException) { }
            catch (InvalidOperationException) { }
            try { child.StandardInput.Close(); }
            catch (IOException) { }
            catch (InvalidOperationException) { }
        }

        private Problem UnexpectedExit()
        {
            string detail = "E06 · 进程中断";
            if (child.HasExited) detail += " · 退出码 " + child.ExitCode.ToString(CultureInfo.InvariantCulture);
            return new Problem("本机服务已停止", "可以重新启动，或查看诊断了解原因。", detail);
        }

        private async Task<Problem> LaunchBrowserAsync(string url)
        {
            try
            {
                await Task.Run(delegate { if (!stopping.Task.IsCompleted) browser(url); });
                return null;
            }
            catch (Exception ex)
            {
                return Problem.SystemError("浏览器未能打开", "本机服务仍在运行。请检查默认浏览器后重试。",
                    "E21 · 打开浏览器", ex);
            }
        }

        private async Task<Problem> ListenAsync()
        {
            if (stopping.Task.IsCompleted) return null;
            update(Phase.Starting, null);
            bool first = true, requested = true;
            Task never = Signal().Task;
            Task timeout = Task.Delay(initialMs);
            Task<string> read = child.StandardOutput.ReadLineAsync();
            while (!stopping.Task.IsCompleted)
            {
                await Task.WhenAny(stopping.Task, exited.Task, read, open.Task, timeout);
                if (stopping.Task.IsCompleted) break;
                if (exited.Task.IsCompleted) return UnexpectedExit();
                if (timeout.IsCompleted)
                {
                    if (first) return new Problem("启动等待超时", "请检查应用文件和本机存储空间后重试。", "E07 · 等待服务");
                    timeout = never;
                    requested = false;
                    update(Phase.BrowserError, new Problem("打开页面超时", "本机服务暂时无响应，请稍后重试。", "E22 · 等待页面"));
                }
                if (open.Task.IsCompleted && !read.IsCompleted)
                {
                    open = Signal();
                    if (!requested)
                    {
                        requested = true;
                        timeout = Task.Delay(reopenMs);
                        update(Phase.Opening, null);
                        Send("OPEN");
                    }
                }
                if (!read.IsCompleted) continue;
                string line = await read;
                if (line == null) return UnexpectedExit();
                read = child.StandardOutput.ReadLineAsync();
                if (!requested || !line.StartsWith("READY ", StringComparison.Ordinal)) continue;
                string url;
                if (!TryLocalUrl(line, out url))
                    return new Problem("启动地址无效", "已拦截异常地址。请检查应用文件后重试。", "E08 · 地址校验");
                if (first) update(Phase.Opening, null);
                first = requested = false;
                timeout = never;
                Task<Problem> opening = LaunchBrowserAsync(url);
                url = line = null;
                Task done = await Task.WhenAny(opening, stopping.Task, exited.Task, Task.Delay(reopenMs));
                if (stopping.Task.IsCompleted || exited.Task.IsCompleted) continue;
                Problem browserError = done == opening ? await opening
                    : new Problem("浏览器响应超时", "请检查浏览器窗口，必要时重新打开。", "E23 · 启动浏览器");
                update(browserError == null ? Phase.Online : Phase.BrowserError, browserError);
            }
            return null;
        }
    }
}
