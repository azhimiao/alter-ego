# ALTER EGO 解剖模型署名

本目录的两套主模型与两套神经扩展均为教学改作，使用 [CC BY-SA 4.0 国际许可](https://creativecommons.org/licenses/by-sa/4.0/deed.zh-hans)。使用或再次发布这些模型时，请保留以下署名、来源与改动说明。[模型许可与适用范围](LICENSE-MODELS.md)另有说明。

首屏文件 `skin-{male,female}.glb` 使用 `tools/anatomy/skin.mjs` 从对应主模型提取体表及呼吸形变，保留原网格，沿用下列署名和 CC BY-SA 4.0 许可。

## 主模型上游署名

> Anatomy: BodyParts3D © The Database Center for Life Science (CC BY 4.0); female organs: Human Reference Atlas 3D Reference Organs, HuBMAP (CC BY 4.0); female body: MakeHuman (CC0). Modified by open-anatomy-3d (https://github.com/MervinR07/open-anatomy-3d), CC BY 4.0.

> BodyParts3D, © The Database Center for Life Science licensed under CC Attribution 4.0 International

[open-anatomy-3d 0.1.0](https://www.npmjs.com/package/open-anatomy-3d/v/0.1.0) 由 [MervinR07](https://github.com/MervinR07/open-anatomy-3d) 将以下资源归组、简化、配准和压缩。原始署名说明及该包的模型许可分别保存在 [OPEN-ANATOMY-ATTRIBUTION.md](OPEN-ANATOMY-ATTRIBUTION.md) 和 [OPEN-ANATOMY-LICENSE.md](OPEN-ANATOMY-LICENSE.md)。

- [BodyParts3D 4.0](https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html)，The Database Center for Life Science。参见[数据库存档许可](https://dbarchive.biosciencedbc.jp/en/bodyparts3d/lic.html)，CC BY 4.0。
- [Human Reference Atlas 3D Reference Organ Set for Female, v1.10](https://doi.org/10.48539/HBM637.DWBM.744)，Kristen Browne 与 Heidi Schlehlein，2026，HuBMAP / Cyberinfrastructure for Network Science Center, Indiana University。部分女性内脏和乳腺组织，CC BY 4.0。
- [MakeHuman](https://github.com/makehumancommunity/makehuman) 的 hm08 基础网格与女性目标外形，经上游配准。基础人物资源使用 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)。

## 主模型补充结构和神经扩展署名

> BodyParts3D, Copyright© 2008 ライフサイエンス統合データベースセンター licensed by CC表示－継承2.1 日本

兼容版本 4.3 的独立对象来自 [BodyParts3D / Anatomography](https://lifesciencedb.jp/bp3d/info_en/license/index.html)。本项目使用 Oliver Case 的 [Body Parts 3D API 数据整理版](https://github.com/olivercase/body_parts_3d_api/tree/fd527e6f4daf732fd814314d9257df5877b844bc) 与其[归档记录](https://doi.org/10.5281/zenodo.22727172)，遵循[署名－相同方式共享 2.1 日本版](https://creativecommons.org/licenses/by-sa/2.1/jp/)。每个补充对象的原始标识、名称和文件校验值在完整源码的 `tools/anatomy/sources.json` 和 `tools/nerves/sources.json` 中。

## 周围神经扩展

BodyParts3D - The Database Center for Life Science - CC-BY-SA 2.1 Japan

Z-Anatomy - The libre 3D atlas of anatomy - CC-BY-SA 4.0

[Z-Anatomy 原始资料](https://github.com/Z-Anatomy/Models-of-human-anatomy/tree/6271cab1422c5b7baf7ee2a16ac21695da1bb295)适用 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)。原始许可和提供者说明见完整源码 `tools/neuroatlas/Z-Anatomy-License.txt`。

## ALTER EGO 的改作

- `extensions-male.glb` 和 `extensions-female.glb` 依据 Z-Anatomy 曲线采样，进行筛选、配准、路径修正、网格生成和形变处理。来源中的镜像教学对象带有明确标记。
- 界面分层缩略图与静态参考图从本项目三维场景渲染，衍生图示以相同条款分享。

- `anatomy-male.glb` 与 `anatomy-female.glb` 采用统一米制坐标、双侧结构标记和中文目录。重建全覆盖仿真外壳、面罩与装甲分色，移除外部生殖组合。补充脑区、脊髓、肺实质、胸腹器官、骨肌等结构，重构肺叶与肝包络，纠正误归类及错位，重新拟合第二套模板并加入呼吸示意形变。
- `nerves-male.glb` 与 `nerves-female.glb` 为独立的部分神经走行扩展。保留来源文件标识，进行几何筛选、坐标变换、配准及体表检查，并加入同步呼吸形变。
- 完整源码另附《解剖资产与空间标定》和《神经模型校准》。所有图谱都经过教学化处理，只供观察与研究交互，不能用于临床定位、诊断、手术规划或个体器官测量。原作者和来源机构未对本项目作临床认证或背书。
