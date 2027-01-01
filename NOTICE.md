# 资源、许可与分发范围

本项目自有软件采用 [ALTER EGO 非商业使用许可协议 1.0](LICENSE)。禁止商业使用。权利人保留原有权利。第三方材料及另有许可声明的文件继续适用各自的条款，不受上述非商业条款额外限制。

## 图谱与画面

- 参考解剖模型、体表、基础和补充神经及相应的坐标、标签、镜像和路径改作采用 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)。保留[上游作者、版本、链接与改动记录](apps/web/public/models/ATTRIBUTION.md)、[适用范围](apps/web/public/models/LICENSE-MODELS.md)、[原图谱署名](apps/web/public/models/OPEN-ANATOMY-ATTRIBUTION.md)与 [Z-Anatomy 声明](tools/neuroatlas/Z-Anatomy-License.txt)。
- 主要来源包括 BodyParts3D © The Database Center for Life Science，HuBMAP Human Reference Atlas，MakeHuman，MervinR07 的 open-anatomy-3d，Z-Anatomy。具体素材及其原始许可见上列文档。
- 图谱衍生的 `samples/ALTER-EGO-Avatar.glb`、`apps/web/public/space/` 中的图层缩图和静态回退图、`docs/screenshots/` 中解剖呈现的改作沿用上述署名和相同方式共享条件。改动含简化、层级与颜色编码、姿态、着装轮廓、交互覆盖和截图排版。展示为教学研究用途，未获来源机构的个人诊断认证。

## 模型和依赖

- Qwen3-0.6B Q8_0 来自 [Qwen 官方仓库](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF)，模型卡和 [Apache 2.0 许可](runtime/qwen/LICENSE)保留在 `runtime/qwen/`。权重由准备脚本向上游获取并核验。
- [Zipformer 语音来源](runtime/models/speech/SOURCES.md)、[语音许可](runtime/models/speech/LICENSE-APACHE-2.0.txt)、[OpenCV Zoo 姿态模型来源](runtime/models/segmentation/SOURCES.md)、[姿态模型许可](runtime/models/segmentation/LICENSE)随对应文件保留。
- [前端依赖来源](docs/前端依赖许可.md)及[许可全文](docs/前端依赖许可.txt)涵盖前端包与字体。Python 和本地推理依赖见[构建记录与许可](tools/portable/README.md)，运行环境重建后保留依赖自带的声明。
- 公开包不附重新分发的 Windows Python 二进制环境。运行库由使用者在自己设备上按锁定来源构建。再次分发本地完整安装目录之前，请核对[微软运行库分发条款](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files?view=msvc-170)及其他组件要求。
- 参考谈话、概念图与原始文档仅在本地交接材料中保留。示例文件和测试截图使用合成资料。APK 供联机预览，签名密钥与个人档案未包含在仓库内。
