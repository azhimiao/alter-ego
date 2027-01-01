# 中庭背景

应用直接显示 [atrium.webp](../../apps/web/public/space/atrium.webp)。这张静态背景为 2400 × 1500 像素的 sRGB 图像，应用启动时无需编译或渲染。前景分身、底座、阴影和操作控件由应用绘制。

## 画面与来源

这座高顶圆厅为本项目原创。设计参考了委托方提供的两张风格图中的明亮天窗、珠光弧面和白色穹顶。图中建筑、天空、云层、照明及材质均由本目录的代码生成。构建过程不读取参考图片，不加载外部贴图、模型或环境光图，也不调用图像生成服务。

画面按 8∶5 构图。中轴上穹顶下沿约在图高的 19%，地面远端约在 60%，分身脚底预留在水平 50%、垂直 78% 附近。窄屏裁切时建议保留画面中轴。

## 在本机重建

仅修改背景时才需要本节工具。已在 Windows x64 上使用支持 C++20 的 GCC 14.2、Python 3.11 和 [requirements.txt](requirements.txt) 中的依赖构建。Pillow 需要包含 WebP 编码支持。使用支持相同选项的其他编译器时，可用环境变量 `CXX` 指定编译器可执行文件。

以下 PowerShell 命令从项目根目录运行。在已安装依赖的环境中，直接运行最后一行即可离线重建。

```powershell
python -m venv .venv-atrium
.\.venv-atrium\Scripts\python.exe -m pip install -r tools/atrium/requirements.txt
.\.venv-atrium\Scripts\python.exe tools/atrium/build.py
```

默认命令会覆盖应用中的背景。以下命令将较低采样的预览写到另一个文件，保留应用中的成品。

```powershell
.\.venv-atrium\Scripts\python.exe tools/atrium/build.py --width 960 --samples 2 --rays 48 --threads 2 --output preview.png
```

默认每个像素采样 3 × 3 个子像素，每个非发光实体顶点使用 192 条半球光线。最多使用 4 个 CPU 工作线程，无需 GPU。编译结果和中间图像在临时目录中生成，程序退出时清理。编译器、浮点运算及 WebP 编码器的版本差异可能影响最终字节。

## 调整画面

| 文件 | 内容 |
| --- | --- |
| [pavilion.hpp](pavilion.hpp) | 设置天窗截面、承重环、弧肋、窗面及地面边缘。场景使用米，Z 轴向上。 |
| [tracer.hpp](tracer.hpp) | 生成参数曲面网格和包围体层次结构，计算光线与场景的交点。 |
| [render.cpp](render.cpp) | 设置相机、天空、材质、漫反射近似、玻璃透射、镜面反射与日光散射。 |
| [build.py](build.py) | 管理本地编译和采样，在线性光下合成地面反射，处理高光并编码图像。 |
