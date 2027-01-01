using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Forms;

namespace AlterEgo
{
    internal enum Glyph { None, Browser, Tray, Retry, Report }

    internal static class Surface
    {
        internal static readonly Color Ink = Color.FromArgb(15, 36, 60);
        internal static readonly Color Slate = Color.FromArgb(66, 96, 122);
        internal static readonly Color Blue = Color.FromArgb(0, 116, 180);

        internal static Font Typeface(string face, float pixels, bool bold)
        {
            return new Font(face, pixels, bold ? FontStyle.Bold : FontStyle.Regular, GraphicsUnit.Pixel);
        }

        internal static void Background(Graphics g, float scale, Image mark)
        {
            if (SystemInformation.HighContrast)
            {
                g.Clear(SystemColors.Window);
                return;
            }
            GraphicsState saved = g.Save();
            g.ScaleTransform(scale, scale);
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.InterpolationMode = InterpolationMode.HighQualityBicubic;
            g.Clear(Color.FromArgb(250, 252, 255));

            // Reflected light above the status area and fine orbital lines at the base.
            RectangleF top = new RectangleF(-1, -1, 490, 119);
            using (LinearGradientBrush glass = new LinearGradientBrush(top, Color.White,
                       Color.FromArgb(215, 236, 253), 19f))
            {
                glass.InterpolationColors = new ColorBlend
                {
                    Colors = new[] { Color.White, Color.FromArgb(242, 249, 255),
                        Color.FromArgb(218, 237, 252), Color.FromArgb(242, 249, 255) },
                    Positions = new[] { 0f, .47f, .85f, 1f }
                };
                g.FillRectangle(glass, top);
            }
            using (Pen edge = new Pen(Color.FromArgb(219, 231, 242)))
                g.DrawLine(edge, 0f, 117.5f, 488f, 117.5f);
            using (Pen ray = new Pen(Color.FromArgb(174, 255, 255, 255), 1.1f))
            using (Pen ray2 = new Pen(Color.FromArgb(36, 64, 156, 216), 1f))
            {
                g.DrawEllipse(ray, 303, 82, 192, 29);
                g.DrawEllipse(ray2, 329, 88, 140, 18);
                g.DrawEllipse(ray, 331, 89, 136, 18);
            }
            using (GraphicsPath path = new GraphicsPath())
            {
                path.AddEllipse(336, 89, 125, 16);
                using (PathGradientBrush shadow = new PathGradientBrush(path))
                {
                    shadow.CenterColor = Color.FromArgb(78, 57, 125, 185);
                    shadow.SurroundColors = new[] { Color.Transparent };
                    g.FillPath(shadow, path);
                }
            }
            g.DrawImage(mark, new Rectangle(346, 0, 106, 106));
            g.Restore(saved);
        }

        internal static void Indicator(Graphics g, float scale, Phase phase, int angle)
        {
            GraphicsState saved = g.Save();
            g.ScaleTransform(scale, scale);
            g.TranslateTransform(29, 139);
            g.SmoothingMode = SmoothingMode.AntiAlias;
            bool issue = phase == Phase.Failed || phase == Phase.BrowserError;
            Color color = issue ? Color.FromArgb(161, 81, 17) :
                phase == Phase.Online ? Color.FromArgb(0, 126, 112) : Blue;
            if (SystemInformation.HighContrast) color = SystemColors.WindowText;
            using (Brush wash = new SolidBrush(Color.FromArgb(22, color)))
            using (Pen stroke = new Pen(color, 2.2f))
            {
                stroke.StartCap = stroke.EndCap = LineCap.Round;
                stroke.LineJoin = LineJoin.Round;
                g.FillEllipse(wash, 0, 0, 27, 27);
                if (issue)
                {
                    g.DrawLine(stroke, 13.5f, 7.2f, 13.5f, 15f);
                    using (Brush dot = new SolidBrush(color)) g.FillEllipse(dot, 12, 18, 3, 3);
                }
                else if (phase == Phase.Online)
                    g.DrawLines(stroke, new[] { new PointF(7.2f, 13.5f), new PointF(11.6f, 17.7f), new PointF(19.8f, 9.4f) });
                else
                    g.DrawArc(stroke, 5.3f, 5.3f, 16.4f, 16.4f, angle, 245);
            }
            g.Restore(saved);
        }
    }

    // Retain standard Button keyboard, focus and accessibility semantics.
    internal sealed class ActionButton : Button
    {
        internal bool Primary, Quiet;
        internal Glyph Symbol;
        internal float ScaleFactor = 1;
        private bool hover, down;

        internal ActionButton(bool primary, bool quiet)
        {
            Primary = primary;
            Quiet = quiet;
            FlatStyle = FlatStyle.Flat;
            FlatAppearance.BorderSize = 0;
            BackColor = Color.FromArgb(250, 252, 255);
            Cursor = Cursors.Hand;
            UseVisualStyleBackColor = false;
            SetStyle(ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint, true);
        }

        protected override void OnMouseEnter(EventArgs e) { hover = true; base.OnMouseEnter(e); Invalidate(); }
        protected override void OnMouseLeave(EventArgs e) { hover = down = false; base.OnMouseLeave(e); Invalidate(); }
        protected override void OnMouseDown(MouseEventArgs e) { down = e.Button == MouseButtons.Left; base.OnMouseDown(e); Invalidate(); }
        protected override void OnMouseUp(MouseEventArgs e) { down = false; base.OnMouseUp(e); Invalidate(); }
        protected override void OnKeyDown(KeyEventArgs e) { down = e.KeyCode == Keys.Space; base.OnKeyDown(e); Invalidate(); }
        protected override void OnKeyUp(KeyEventArgs e) { down = false; base.OnKeyUp(e); Invalidate(); }
        protected override void OnLostFocus(EventArgs e) { down = false; base.OnLostFocus(e); Invalidate(); }

        private static GraphicsPath Box(float width, float height)
        {
            GraphicsPath path = new GraphicsPath();
            const float d = 18;
            path.AddArc(1, 1, d, d, 180, 90);
            path.AddArc(width - d - 1, 1, d, d, 270, 90);
            path.AddArc(width - d - 1, height - d - 1, d, d, 0, 90);
            path.AddArc(1, height - d - 1, d, d, 90, 90);
            path.CloseFigure();
            return path;
        }

        private void DrawSymbol(Graphics g, Color ink, float x, float y)
        {
            g.TranslateTransform(x, y);
            using (Pen p = new Pen(ink, 1.55f))
            {
                p.StartCap = p.EndCap = LineCap.Round;
                p.LineJoin = LineJoin.Round;
                if (Symbol == Glyph.Browser)
                {
                    g.DrawLines(p, new[] { new Point(7, 3), new Point(2, 3), new Point(2, 15), new Point(14, 15), new Point(14, 10) });
                    g.DrawLines(p, new[] { new Point(10, 2), new Point(15, 2), new Point(15, 7) });
                    g.DrawLine(p, 7, 10, 15, 2);
                }
                if (Symbol == Glyph.Tray)
                {
                    g.DrawLine(p, 8, 1, 8, 10);
                    g.DrawLines(p, new[] { new Point(4, 6), new Point(8, 10), new Point(12, 6) });
                    g.DrawLines(p, new[] { new Point(1, 11), new Point(1, 14), new Point(15, 14), new Point(15, 11) });
                }
                if (Symbol == Glyph.Retry)
                {
                    g.DrawArc(p, 2, 2, 12, 12, 2, 306);
                    g.DrawLines(p, new[] { new Point(10, 5), new Point(14, 5), new Point(14, 1) });
                }
                if (Symbol == Glyph.Report)
                {
                    g.DrawRectangle(p, 3, 1, 10, 14);
                    g.DrawLine(p, 6, 6, 10, 6);
                    g.DrawLine(p, 6, 10, 10, 10);
                }
            }
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.Clear(SystemInformation.HighContrast ? SystemColors.Window : BackColor);
            float k = ScaleFactor;
            float width = Width / k, height = Height / k;
            bool hot = Enabled && (hover || down);
            Color fill = Primary ? (down ? Color.FromArgb(0, 80, 135) : hot ?
                Color.FromArgb(0, 98, 157) : Surface.Blue) :
                (hot ? Color.FromArgb(229, 241, 253) : Quiet ? Color.Transparent : Color.White);
            Color border = Primary || Quiet ? fill : Color.FromArgb(196, 214, 229);
            Color ink = Primary ? Color.White : Quiet ? Surface.Slate : Surface.Ink;
            if (!Enabled)
            {
                fill = border = Quiet ? Color.Transparent : Color.FromArgb(232, 239, 246);
                ink = Color.FromArgb(125, 144, 164);
            }
            if (SystemInformation.HighContrast)
            {
                fill = Primary && Enabled ? SystemColors.Highlight : SystemColors.Window;
                ink = !Enabled ? SystemColors.GrayText : Primary ? SystemColors.HighlightText : SystemColors.WindowText;
                border = SystemColors.WindowText;
            }
            GraphicsState saved = g.Save();
            g.ScaleTransform(k, k);
            g.SmoothingMode = SmoothingMode.AntiAlias;
            using (GraphicsPath path = Box(width, height))
            using (Brush brush = new SolidBrush(fill))
            using (Pen stroke = new Pen(border))
            {
                g.FillPath(brush, path);
                g.DrawPath(stroke, path);
            }
            TextFormatFlags format = TextFormatFlags.NoPadding | TextFormatFlags.NoPrefix |
                TextFormatFlags.SingleLine | TextFormatFlags.VerticalCenter;
            float textWidth = TextRenderer.MeasureText(Text, Font, Size.Empty, format).Width / k;
            int gap = Symbol == Glyph.None ? 0 : 24;
            float x = Quiet ? 2 : (width - textWidth - gap) / 2;
            if (Symbol != Glyph.None) DrawSymbol(g, ink, x, (height - 16) / 2);
            g.Restore(saved);
            Rectangle bounds = new Rectangle((int)Math.Round((x + gap) * k), 0, Width, Height);
            TextRenderer.DrawText(g, Text, Font, bounds, ink, format);
            if (Focused && ShowFocusCues)
                ControlPaint.DrawFocusRectangle(g, Rectangle.Inflate(ClientRectangle, -5, -5), ink, fill);
        }
    }
}
