using System;
using System.IO;
using System.Reflection;
using System.Security.Cryptography;
using System.Security.Principal;
using System.Text;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("ALTER EGO")]
[assembly: AssemblyProduct("ALTER EGO")]
[assembly: AssemblyDescription("身心数字孪生 · 本机启动器")]
[assembly: AssemblyFileVersion("1.0.1.0")]
[assembly: AssemblyVersion("1.0.0.0")]

namespace AlterEgo
{
    internal static class Program
    {
        // A per-session event also acts as the instance guard. A second launch
        // during startup is remembered until the first form begins pumping events.
        internal static EventWaitHandle Instance(string root, out bool first)
        {
            string path = Path.GetFullPath(root).TrimEnd('\\').ToUpperInvariant();
            using (WindowsIdentity identity = WindowsIdentity.GetCurrent())
            using (SHA256 digest = SHA256.Create())
            {
                string key = identity.User.Value + "\n" + path;
                string id = BitConverter.ToString(digest.ComputeHash(Encoding.UTF8.GetBytes(key))).Replace("-", "");
                return new EventWaitHandle(false, EventResetMode.AutoReset, @"Local\AlterEgo." + id, out first);
            }
        }

        [STAThread]
        private static void Main()
        {
            string root = AppDomain.CurrentDomain.BaseDirectory;
            try
            {
                bool first;
                using (EventWaitHandle wake = Instance(root, out first))
                {
                    if (!first)
                    {
                        wake.Set();
                        return;
                    }
                    Application.SetUnhandledExceptionMode(UnhandledExceptionMode.ThrowException);
                    Application.EnableVisualStyles();
                    Application.SetCompatibleTextRenderingDefault(false);
                    using (LauncherForm form = new LauncherForm(root, wake, ManagedService.OpenInDefaultBrowser))
                        Application.Run(form);
                }
            }
            catch (Exception e)
            {
                Problem problem = Problem.SystemError("启动器无法继续运行", "请完整解压应用包后重试。",
                    "E00 · 启动器", e);
                MessageBox.Show(problem.Report(root), "ALTER EGO · 启动诊断", MessageBoxButtons.OK, MessageBoxIcon.Warning);
            }
        }
    }
}
