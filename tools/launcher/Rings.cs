// Geometry and renderer for the ALTER EGO mark. Build-time only, no asset downloads.
using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Runtime.InteropServices;

static class Rings
{
    const double Radius = .60;
    const double Offset = .28;
    static readonly double Roll = -34 * Math.PI / 180;
    static readonly double Tilt = 34 * Math.PI / 180;
    static readonly double Cr = Math.Cos(Roll), Sr = Math.Sin(Roll);
    static readonly double Ct = Math.Cos(Tilt), St = Math.Sin(Tilt);
    static readonly int[] Blue = {
        0x093878, 0x006DAE, 0x82D9FE, 0x007EC6, 0x00569A,
        0x028FD0, 0x66CFF6, 0xF6FFFF, 0x63C5F4, 0x188DCA };
    static readonly int[] Silver = {
        0x28496D, 0x769CBC, 0xEAF9FF, 0x7094AF, 0x365E85,
        0x82A6C8, 0xC6DBEE, 0xFFFFFF, 0xD8EAF7, 0x87B5D7 };
    struct Point3
    {
        public double X, Y, Z, R, G, B;
    }

    static double Clamp(double a) { return Math.Min(1, Math.Max(a, 0)); }

    static Point3 Vertex(double a, double b, int side, double tube, double scale)
    {
        double ca = Math.Cos(a), sa = Math.Sin(a), cb = Math.Cos(b), sb = Math.Sin(b);
        double x = side * Offset + ca * Radius, y = sa * Radius * Ct, z = sa * Radius * St * side;
        double dx = ca * cb, dy = sa * cb * Ct - sb * St * side, dz = sa * cb * St * side + sb * Ct;
        x += tube * dx;
        y += tube * dy;
        z += tube * dz;
        Point3 p = new Point3();
        p.X = scale * (1 + x * Cr - y * Sr);
        p.Y = scale * (1 + x * Sr + y * Cr);
        p.Z = z;

        // Sample an overhead strip light and a blue-grey floor in reflection.
        double nx = dx * Cr - dy * Sr, ny = dx * Sr + dy * Cr;
        double rx = 2 * nx * dz, ry = 2 * ny * dz, rz = 2 * dz * dz - 1;
        double v = Clamp(.5 + .48 * (.19 * rx - .95 * ry + .22 * rz));
        int[] palette = side < 0 ? Blue : Silver;
        double position = v * (palette.Length - 1);
        int i = Math.Min(palette.Length - 2, (int)position);
        double blend = position - i;
        double shine = Math.Pow(Clamp(-.75 * rx - .55 * ry + .37 * rz), 18) * .8;
        double edge = Math.Pow(1 - Clamp(dz), 3);
        double light = 1 - .32 * edge + .1 * (-.7 * nx - .7 * ny);
        // Nearest distance to the other torus, in its local frame.
        double ox = x + side * Offset, oy = y * Ct - z * St * side, oz = y * St * side + z * Ct;
        double d = Math.Sqrt(ox * ox + oy * oy) - Radius;
        double gap = Math.Max(0, Math.Sqrt(d * d + oz * oz) - tube);
        light *= 1 - .42 * Math.Exp(-gap * 6);
        p.R = Shade(palette[i], palette[i + 1], 16, blend, light, shine);
        p.G = Shade(palette[i], palette[i + 1], 8, blend, light, shine);
        p.B = Shade(palette[i], palette[i + 1], 0, blend, light, shine);
        return p;
    }

    static double Shade(int a, int b, int shift, double f, double light, double shine)
    {
        double pigment = ((a >> shift) & 255) * (1 - f) + ((b >> shift) & 255) * f;
        return Math.Min(255, pigment * light * (1 - shine) + shine * 255);
    }

    static void Triangle(Point3 a, Point3 b, Point3 c, int size, double[] depth, int[] pixels)
    {
        double dx = b.X - a.X, dy = b.Y - a.Y, ex = c.X - a.X, ey = c.Y - a.Y;
        double det = dx * ey - dy * ex;
        if (Math.Abs(det) < 1e-9) return;
        int x0 = Math.Max(0, (int)Math.Min(a.X, Math.Min(b.X, c.X)));
        int y0 = Math.Max(0, (int)Math.Min(a.Y, Math.Min(b.Y, c.Y)));
        int x1 = Math.Min(size - 1, (int)Math.Max(a.X, Math.Max(b.X, c.X)));
        int y1 = Math.Min(size - 1, (int)Math.Max(a.Y, Math.Max(b.Y, c.Y)));
        for (int y = y0; y <= y1; y++)
        for (int x = x0; x <= x1; x++)
        {
            double sx = x + .5 - a.X, sy = y + .5 - a.Y;
            double u = (sx * ey - sy * ex) / det, v = (sy * dx - sx * dy) / det;
            double w = 1 - u - v;
            if (Math.Min(w, Math.Min(u, v)) < -1e-8) continue;
            int index = x + y * size;
            double z = w * a.Z + u * b.Z + v * c.Z + 1;
            if (z <= depth[index]) continue;
            depth[index] = z;
            pixels[index] = (255 << 24) | ((int)(w * a.R + u * b.R + v * c.R) << 16)
                | ((int)(w * a.G + u * b.G + v * c.G) << 8) | (int)(w * a.B + u * b.B + v * c.B);
        }
    }

    static int[] Render(int size)
    {
        int samples = size < 96 ? 8 : 4;
        int width = size * samples;
        double[] depth = new double[width * width];
        int[] pixels = new int[depth.Length];
        double tube = size < 24 ? .148 : size < 64 ? .134 : .111;
        const int n = 240, m = 148;
        for (int side = -1; side <= 1; side += 2)
        {
            Point3[] previous = new Point3[m + 1];
            for (int i = 0; i <= n; i++)
            {
                Point3[] row = new Point3[m + 1];
                for (int j = 0; j <= m; j++)
                {
                    row[j] = Vertex(2 * i * Math.PI / n, 2 * j * Math.PI / m, side, tube, width / 2.0);
                    if (i == 0 || j == 0) continue;
                    Triangle(previous[j - 1], row[j - 1], row[j], width, depth, pixels);
                    Triangle(previous[j - 1], previous[j], row[j], width, depth, pixels);
                }
                previous = row;
            }
        }
        int[] reduced = new int[size * size];
        for (int p = 0; p < reduced.Length; p++)
        {
            int offset = (p / size * width + p % size) * samples;
            int count = 0, r = 0, g = 0, b = 0;
            for (int y = 0; y < samples; y++)
            for (int x = 0; x < samples; x++)
            {
                int pixel = pixels[offset + x + y * width];
                if (pixel == 0) continue;
                count++;
                r += (pixel >> 16) & 255;
                g += (pixel >> 8) & 255;
                b += pixel & 255;
            }
            if (count > 0) reduced[p] = ((count * 255 / samples / samples) << 24)
                | ((r / count) << 16) | ((g / count) << 8) | (b / count);
        }
        return reduced;
    }

    static byte[] Encode(int size)
    {
        int[] rgba = Render(size);
        using (MemoryStream output = new MemoryStream())
        {
            if (size >= 128)
            {
                using (Bitmap bmp = new Bitmap(size, size, PixelFormat.Format32bppArgb))
                {
                    BitmapData data = bmp.LockBits(new Rectangle(0, 0, size, size),
                        ImageLockMode.WriteOnly, PixelFormat.Format32bppArgb);
                    Marshal.Copy(rgba, 0, data.Scan0, rgba.Length);
                    bmp.UnlockBits(data);
                    bmp.Save(output, ImageFormat.Png);
                }
            }
            else
            {
                // Uncompressed icon frames for older Windows shell image lists.
                BinaryWriter w = new BinaryWriter(output);
                w.Write(40); w.Write(size); w.Write(size * 2);
                w.Write((short)1); w.Write((short)32);
                w.Write(0); w.Write(size * size * 4);
                for (int i = 0; i < 4; i++) w.Write(0);
                for (int y = size - 1; y >= 0; y--)
                    for (int x = 0; x < size; x++) w.Write(rgba[y * size + x]);
                for (int y = size - 1; y >= 0; y--)
                {
                    byte[] mask = new byte[((size + 31) / 32) * 4];
                    for (int x = 0; x < size; x++)
                        if (rgba[y * size + x] == 0) mask[x / 8] |= (byte)(128 >> (x % 8));
                    w.Write(mask);
                }
            }
            return output.ToArray();
        }
    }

    public static void Main(string[] args)
    {
        int[] sizes = {16, 20, 24, 32, 40, 48, 64, 96, 128, 256};
        byte[][] frames = Array.ConvertAll(sizes, Encode);
        using (BinaryWriter w = new BinaryWriter(File.Create(args[0])))
        {
            w.Write((short)0); w.Write((short)1); w.Write((short)sizes.Length);
            int start = 6 + sizes.Length * 16;
            for (int i = 0; i < sizes.Length; i++)
            {
                w.Write((byte)sizes[i]); w.Write((byte)sizes[i]); w.Write((short)0);
                w.Write((short)1); w.Write((short)32);
                w.Write(frames[i].Length); w.Write(start);
                start += frames[i].Length;
            }
            foreach (byte[] frame in frames) w.Write(frame);
        }
        File.WriteAllBytes(args[1], frames[frames.Length - 1]);
    }
}
