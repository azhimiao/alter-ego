"""离线构建中庭背景。只用 CPU，无外部图片和运行时资源。"""

import argparse
import os
from pathlib import Path
import subprocess
import tempfile

os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter


HERE = Path(__file__).resolve().parent
ASSET = HERE.parent.parent / "apps/web/public/space/atrium.webp"


def diffuse(rgb, sigma):
    """对线性光通道做柔光卷积，多尺度缩放控制内存和耗时。"""
    h, w = rgb.shape[:2]
    sy, sx = sigma if isinstance(sigma, tuple) else (sigma, sigma)
    down = max(1, int(min(sy, sx) / 2.5))
    if down <= 1:
        return gaussian_filter(rgb, (sy, sx, 0))
    output = np.empty_like(rgb)
    for channel in range(rgb.shape[2]):
        small = Image.fromarray(rgb[:, :, channel]).resize(
            (w // down, h // down), Image.Resampling.BOX
        )
        smooth = gaussian_filter(np.asarray(small), (sy / down, sx / down))
        output[:, :, channel] = Image.fromarray(smooth).resize(
            (w, h), Image.Resampling.BICUBIC
        )
    return output


def grade(raw, width, height):
    data = np.fromfile(raw, dtype="<f4").reshape(height, width, 7)
    intensity = data[:, :, 0:3].copy()
    weight = data[:, :, 6:7]
    # 从接触点向前逐渐增大磨砂半径。亮度和覆盖率一起卷积，消除边缘漏光。
    reflection = data[:, :, 3:7]
    v = np.arange(height, dtype="f4")[:, None, None] / height
    delta = np.clip((v - .66) / .28, 0, 1)
    for radius, amount in ((.002, 1 - delta), (.014, delta)):
        soft = diffuse(reflection, (height * radius, height * radius * .54))
        intensity += soft[:, :, :3] * (weight * amount / np.maximum(soft[:, :, 3:4], .001))
    del data, reflection, soft
    bright = np.maximum(intensity - 1.17, 0)
    intensity += .069 * diffuse(bright, height * .0046)
    intensity += .036 * diffuse(bright, height * .036)
    del bright
    # 在高光压缩前轻微柔化亮部，保留线状灯带的轮廓。
    intensity = diffuse(intensity, height * .00051)
    intensity *= np.asarray([1.037, 1.0, .996], dtype="f4")
    # 高光滚降和 sRGB 编码。
    luma = np.sum(intensity * np.asarray([.2126, .7152, .0722], dtype="f4"), axis=-1, keepdims=True)
    x = np.maximum(.679 * (.83 * intensity + .17 * luma), 0)
    knee = .635
    x = np.where(x > knee, 1 - (1 - knee) * np.exp((knee - x) / (1 - knee)), x)
    x = np.where(x < .0031308, 12.92 * x, 1.055 * x ** (1 / 2.4) - .055)
    rng = np.random.default_rng(20261231)
    noise = rng.standard_normal((height, width, 1), dtype="f4")
    return Image.fromarray(np.clip(x * 255 + .69 * noise + .5, 0, 255).astype("u1"))


def build():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--width", type=int, default=2400)
    p.add_argument("--samples", type=int, default=3, help="每轴子像素采样数")
    p.add_argument("--rays", type=int, default=192, help="每顶点半球采样数")
    p.add_argument("--threads", type=int, choices=range(1, 5), default=4)
    p.add_argument("--output", type=Path, default=ASSET)
    args = p.parse_args()
    width = args.width
    height = round(width * 5 / 8)
    if width < 320 or args.samples < 1 or args.rays < 1:
        p.error("宽度至少 320 像素，采样数为正整数。")
    with tempfile.TemporaryDirectory(prefix="atrium-") as tmp:
        exe = Path(tmp) / ("render.exe" if os.name == "nt" else "render")
        raw = Path(tmp) / "buffer.raw"
        subprocess.run([
            os.getenv("CXX", "g++"), "-std=c++20", "-O3", "-fno-math-errno",
            "-ffp-contract=off", "-pthread", str(HERE / "render.cpp"), "-o", str(exe)
        ], check=True)
        subprocess.run([
            str(exe), raw.name, str(width), str(height),
            str(args.samples), str(args.rays), str(args.threads)
        ], cwd=tmp, check=True)
        photo = grade(raw, width, height)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    if args.output.suffix.lower() == ".webp":
        photo.save(args.output, quality=96, method=6)
    else:
        photo.save(args.output)
    print(f"{args.output} ({width} × {height})")


if __name__ == "__main__":
    build()
