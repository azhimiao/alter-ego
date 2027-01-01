using System;
using System.Diagnostics;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;
using Timer = System.Windows.Forms.Timer;

namespace AlterEgo
{
    internal sealed class LauncherForm : Form
    {
        private readonly string root;
        private readonly EventWaitHandle wake;
        private readonly Action<string> browser;
        private readonly Bitmap rings;
        private readonly Icon appIcon;
        private readonly Label brand = Caption(), tagline = Caption(), title = Caption(), hint = Caption(), elapsed = Caption();
        private readonly ActionButton browse = new ActionButton(true, false);
        private readonly ActionButton auxiliary = new ActionButton(false, true);
        private readonly ActionButton quit = new ActionButton(false, false);
        private readonly TextBox details = new TextBox();
        private readonly NotifyIcon tray = new NotifyIcon();
        private readonly ContextMenuStrip menu = new ContextMenuStrip();
        private readonly ToolStripItem trayOpen, trayQuit;
        private readonly Timer tick = new Timer();
        private readonly Stopwatch since = new Stopwatch();
        private readonly bool motion;
        // WinForms can keep an equal Font instance when Font is assigned.
        // Cache each DPI for the lifetime of all controls using those fonts.
        private readonly Dictionary<int, Font[]> fontsByDpi = new Dictionary<int, Font[]>();
        private float scale = 1;
        private bool expanded, exiting;
        private string report;
        private Phase phase;
        private ManagedService service;

        [DllImport("user32.dll")]
        private static extern bool SystemParametersInfo(uint action, uint unused, out int value, uint flags);

        [DllImport("user32.dll")]
        private static extern uint GetDpiForWindow(IntPtr hwnd);

        private static Label Caption()
        {
            return new Label
            {
                AutoSize = false, BackColor = Color.Transparent, TextAlign = ContentAlignment.MiddleLeft,
                UseMnemonic = false, AccessibleRole = AccessibleRole.StaticText
            };
        }

        internal LauncherForm(string root, EventWaitHandle wake, Action<string> browser)
        {
            this.root = root;
            this.wake = wake;
            this.browser = browser;
            Text = "ALTER EGO · 本机启动器";
            AccessibleName = Text;
            AutoScaleMode = AutoScaleMode.None;
            StartPosition = FormStartPosition.CenterScreen;
            FormBorderStyle = FormBorderStyle.FixedSingle;
            MaximizeBox = false;
            DoubleBuffered = true;
            BackColor = Color.FromArgb(250, 252, 255);
            appIcon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            Icon = appIcon;
            using (Stream stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("Rings.png"))
            using (Image source = Image.FromStream(stream)) rings = new Bitmap(source);

            brand.Text = "A L T E R  E G O";
            brand.AccessibleName = "ALTER EGO";
            tagline.Text = "身心数字孪生";
            elapsed.TextAlign = ContentAlignment.MiddleRight;
            details.Multiline = true;
            details.ReadOnly = true;
            details.ScrollBars = ScrollBars.Vertical;
            details.BorderStyle = BorderStyle.FixedSingle;
            details.Visible = false;
            details.AccessibleName = "启动诊断信息，可选中并复制";
            browse.TabIndex = 0;
            auxiliary.TabIndex = 1;
            quit.TabIndex = 2;
            details.TabIndex = 3;
            browse.Click += delegate { RequestPage(); };
            auxiliary.Click += delegate { if (report == null) ToTray(); else ToggleReport(); };
            quit.Click += delegate { Close(); };
            Controls.AddRange(new Control[] { brand, tagline, title, hint, elapsed, browse, auxiliary, quit, details });
            AcceptButton = browse;

            menu.Items.Add("显示启动器", null, delegate { Reveal(); });
            trayOpen = menu.Items.Add("打开浏览器", null, delegate { RequestPage(); });
            menu.Items.Add(new ToolStripSeparator());
            trayQuit = menu.Items.Add("停止并退出", null, delegate { Close(); });
            tray.Icon = appIcon;
            tray.ContextMenuStrip = menu;
            tray.MouseClick += delegate(object sender, MouseEventArgs e) { if (e.Button == MouseButtons.Left) Reveal(); };
            int animation;
            motion = !SystemParametersInfo(0x1042, 0, out animation, 0) || animation != 0;
            tick.Tick += OnTick;
            ApplyScale(96);
            Present(Phase.Checking, null);
        }

        protected override void OnShown(EventArgs e)
        {
            base.OnShown(e);
            tick.Start();
            StartService();
        }

        private async void StartService()
        {
            if (service != null || exiting) return;
            service = new ManagedService(root, browser, Present);
            Problem failure = await service.RunAsync();
            service = null;
            if (IsDisposed) return;
            if (exiting) Close();
            else if (failure != null) Present(Phase.Failed, failure);
        }

        private void RequestPage()
        {
            if (exiting) return;
            if (phase == Phase.Failed) StartService();
            else if (service != null && (phase == Phase.Online || phase == Phase.BrowserError))
            {
                Present(Phase.Opening, null);
                service.Open();
            }
        }

        private void ToTray()
        {
            if (exiting) return;
            tray.Visible = true;
            Hide();
        }

        private void Reveal()
        {
            if (exiting) return;
            if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Normal;
            if (!Visible) Show();
            tray.Visible = false;
            BringToFront();
            Activate();
        }

        protected override void OnResize(EventArgs e)
        {
            base.OnResize(e);
            if (WindowState == FormWindowState.Minimized && Visible) ToTray();
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            if (service != null)
            {
                // A session shutdown must not hold up Windows. Closing stdin is
                // equivalent to STOP even if Windows ends the UI message loop.
                if (e.CloseReason != CloseReason.WindowsShutDown &&
                    e.CloseReason != CloseReason.TaskManagerClosing)
                    e.Cancel = true;
                if (!exiting)
                {
                    if (e.Cancel && tray.Visible) Reveal();
                    exiting = true;
                    Present(Phase.Stopping, null);
                    service.Stop();
                }
            }
            base.OnFormClosing(e);
        }

        private void OnTick(object sender, EventArgs e)
        {
            if (wake.WaitOne(0) && !exiting)
            {
                Reveal();
                RequestPage();
            }
            if (!Visible || !Busy) return;
            if (motion) Invalidate(Units(27, 137, 31, 31));
            long seconds = since.ElapsedMilliseconds / 1000;
            string label = seconds >= 3 ? seconds + " 秒" : "";
            if (elapsed.Text != label) elapsed.Text = label;
        }

        private bool Busy
        {
            get { return phase != Phase.Online && phase != Phase.BrowserError && phase != Phase.Failed; }
        }

        private void ToggleReport()
        {
            expanded = !expanded;
            auxiliary.Text = expanded ? "收起诊断" : "查看诊断";
            details.Visible = expanded;
            AdjustSize();
            if (expanded)
            {
                details.Focus();
                details.SelectAll();
            }
        }

        internal void Present(Phase state, Problem issue)
        {
            if (exiting && state != Phase.Stopping) return;
            if (phase != state) since.Restart();
            phase = state;
            expanded = false;
            details.Visible = false;
            elapsed.Text = "";
            report = issue == null ? null : issue.Report(root);
            details.Text = report ?? "";
            switch (state)
            {
                case Phase.Checking:
                    title.Text = "正在检查应用文件";
                    hint.Text = "正在准备随应用提供的运行组件。";
                    break;
                case Phase.Starting:
                    title.Text = "正在启动本机服务";
                    hint.Text = "准备就绪后，页面将在默认浏览器中自动打开。";
                    break;
                case Phase.Opening:
                    title.Text = "正在打开浏览器";
                    hint.Text = "本机服务已就绪，正在打开工作台。";
                    break;
                case Phase.Online:
                    title.Text = "本机服务已就绪";
                    hint.Text = "使用时请保留本窗口，可缩小到托盘。";
                    break;
                case Phase.Stopping:
                    title.Text = "正在停止本机服务";
                    hint.Text = "正在等待当前操作结束，请稍候。";
                    break;
                default:
                    title.Text = issue.Title;
                    hint.Text = issue.Hint;
                    break;
            }
            bool failed = state == Phase.Failed;
            bool stopping = state == Phase.Stopping;
            browse.Symbol = failed ? Glyph.Retry : Glyph.Browser;
            browse.Text = trayOpen.Text = failed ? "重新启动" : "打开浏览器";
            browse.Enabled = trayOpen.Enabled = !Busy;
            auxiliary.Symbol = issue == null ? Glyph.Tray : Glyph.Report;
            auxiliary.Text = issue == null ? "缩小到托盘" : "查看诊断";
            auxiliary.Enabled = !stopping;
            quit.Text = trayQuit.Text = failed ? "退出" : "停止并退出";
            quit.Enabled = trayQuit.Enabled = !stopping;
            tray.Text = "ALTER EGO · " + title.Text;
            tick.Interval = Busy && motion ? 45 : 220;
            AdjustSize();
            Invalidate();
            if (issue != null && tray.Visible) Reveal();
        }

        private Rectangle Units(float x, float y, float w, float h)
        {
            return new Rectangle(Px(x), Px(y), Px(w), Px(h));
        }

        private int Px(float value) { return (int)Math.Round(value * scale); }

        private void AdjustSize()
        {
            int height = Px(expanded ? 408 : 282);
            if (expanded && IsHandleCreated)
            {
                Rectangle screen = Screen.FromControl(this).WorkingArea;
                // Leave the controls accessible on small, high-DPI screens. The
                // diagnostic pane scrolls and still allows copying the whole report.
                height = Math.Max(Px(322), Math.Min(height, screen.Height - (Height - ClientSize.Height)));
                details.Height = height - Px(296);
                ClientSize = new Size(Px(488), height);
                if (Bottom > screen.Bottom) Top = Math.Max(screen.Top, screen.Bottom - Height);
            }
            else ClientSize = new Size(Px(488), height);
        }

        internal void ApplyScale(int dpi)
        {
            if (dpi <= 0) return;
            float factor = dpi / 96f;
            Font[] faces;
            if (!fontsByDpi.TryGetValue(dpi, out faces))
            {
                faces = new[] {
                    Surface.Typeface("Segoe UI Semibold", 25 * factor, false),
                    Surface.Typeface("Microsoft YaHei UI", 14 * factor, false),
                    Surface.Typeface("Microsoft YaHei UI", 19 * factor, true),
                    Surface.Typeface("Microsoft YaHei UI", 14 * factor, true),
                    Surface.Typeface("Microsoft YaHei UI", 13 * factor, false),
                    Surface.Typeface("Microsoft YaHei UI", 15 * factor, false)
                };
                fontsByDpi.Add(dpi, faces);
            }
            SuspendLayout();
            scale = factor;
            brand.Font = faces[0];
            hint.Font = quit.Font = auxiliary.Font = faces[1];
            title.Font = faces[2];
            browse.Font = faces[3];
            elapsed.Font = details.Font = faces[4];
            tagline.Font = faces[5];
            brand.Bounds = Units(26, 23, 298, 40);
            tagline.Bounds = Units(28, 62, 256, 27);
            title.Bounds = Units(63, 133, 310, 38);
            elapsed.Bounds = Units(378, 136, 81, 32);
            hint.Bounds = Units(63, 170, 411, 28);
            auxiliary.Bounds = Units(28, 216, 120, 42);
            quit.Bounds = Units(178, 216, 122, 42);
            browse.Bounds = Units(308, 216, 152, 42);
            details.Bounds = Units(28, 274, 432, 112);
            browse.ScaleFactor = auxiliary.ScaleFactor = quit.ScaleFactor = scale;
            brand.ForeColor = title.ForeColor = details.ForeColor = SystemInformation.HighContrast ? SystemColors.WindowText : Surface.Ink;
            tagline.ForeColor = hint.ForeColor = elapsed.ForeColor = SystemInformation.HighContrast ? SystemColors.WindowText : Surface.Slate;
            details.BackColor = SystemColors.Window;
            AdjustSize();
            ResumeLayout(false);
            Invalidate(true);
        }

        protected override void OnHandleCreated(EventArgs e)
        {
            base.OnHandleCreated(e);
            int dpi;
            try { dpi = (int)GetDpiForWindow(Handle); }
            catch (EntryPointNotFoundException) { using (Graphics g = CreateGraphics()) dpi = (int)g.DpiX; }
            if (dpi > 0) ApplyScale(dpi);
        }

        protected override void WndProc(ref Message m)
        {
            if (m.Msg == 0x02E0 && m.LParam != IntPtr.Zero) // WM_DPICHANGED
            {
                int dpi = m.WParam.ToInt32() & 0xffff;
                Point origin = new Point(Marshal.ReadInt32(m.LParam), Marshal.ReadInt32(m.LParam, 4));
                ApplyScale(dpi);
                Location = origin;
                m.Result = IntPtr.Zero;
                return;
            }
            base.WndProc(ref m);
        }

        protected override void OnPaintBackground(PaintEventArgs e)
        {
            if (rings == null) base.OnPaintBackground(e);
            else Surface.Background(e.Graphics, scale, rings);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            int angle = motion ? (int)(since.ElapsedMilliseconds * .28 % 360) : 280;
            Surface.Indicator(e.Graphics, scale, phase, angle);
            base.OnPaint(e);
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing && !IsDisposed)
            {
                if (service != null) service.Stop();
                tick.Dispose();
                tray.Visible = false;
                tray.Dispose();
                menu.Dispose();
                // Labels still need their assigned fonts during handle teardown.
                base.Dispose(true);
                foreach (Font[] group in fontsByDpi.Values)
                    foreach (Font face in group) face.Dispose();
                fontsByDpi.Clear();
                if (rings != null) rings.Dispose();
                if (appIcon != null) appIcon.Dispose();
                return;
            }
            base.Dispose(disposing);
        }
    }
}
