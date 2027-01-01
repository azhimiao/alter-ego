# 表层光丝

分身大厅的细线是手绘光效，只修饰训练服的表层。青白线和淡金线不指代神经、血管、症状或测量值。查看解剖结构、剖切、单独显示或对比历史时，主场景关闭该层。光丝也不会响应鼠标拾取。

## 重建

在项目根目录安装 `package-lock.json` 锁定的依赖后运行。已使用 Node.js 20.11.0、Three.js 0.180.0 复建。生成过程只读本地文件，不需要网络或人体照片。

```powershell
node tools/filaments/weave.cjs
Get-FileHash -LiteralPath apps/web/public/space/filaments.json -Algorithm SHA256
npm run typecheck
npm run build
```

脚本读取 `apps/web/public/models/anatomy-{female,male}.glb` 的 `skin` 网格，覆盖生成 [filaments.json](../../apps/web/public/space/filaments.json)。运行时直接从前端包中读取投影结果。仅修改体型或关节姿势，无需重建。若更换主网格或重排顶点、三角面，需要重新投影并验收。新网格没有匹配的拓扑签名时会跳过光丝。

当前两套网格各有 122 条线。女模有 8,513 个采样点，男模有 8,618 个采样点。独立重建得到的 JSON 共 117,964 字节，SHA-256 如下。

```text
5e1f54989ac1a0702239e3adcf8b46ee76b20bd24303b029a8a74143f21aabb5
```

## 绘制与蒙皮

[weave.cjs](weave.cjs) 按正、背、左右四个视角向体表投影样条。每个采样点存放三角面编号和两个重心坐标。曲线穿过轮廓间隙时断开，避免跨接手臂和躯干。投影点基于两套教学外壳，保存的文件不包含个人外形。

[filaments.ts](../../apps/web/src/components/scene/filaments.ts) 从已拟合的外壳位置、法线和相对呼吸位移构造光带。每个采样点先合并三角面三个顶点对每根骨骼的位置贡献，保留所有非零权重。相邻点的贡献差给出切线，屈肘时光带可以随之转向。着色器共享外壳骨骼，先叠加吸气位移，再应用当前骨骼矩阵。光线沿表面法线外移约 0.85 毫米，结合深度测试、背侧渐隐和亚像素抗锯齿，减少遮挡处的闪烁。

调用 `createFilaments(skin)` 前先完成表层拟合和关节绑定。将返回的 `group` 和 `skin` 放在同一父节点，每帧传入 `update(opacity, elapsedSeconds, breath)`。呼吸值与 `skin` 第一项形变权重保持一致。更换网格时调用 `dispose()` 释放该层的几何、材质与纹理。骨架由外壳管理。未蒙皮的旧版外壳可继续使用仅带呼吸的路径。

## 复核要点

- 分别查看两种体型的正面、侧面和背面，尤其注意肩、肘、颈和手腕。切换姿态、旋转或更换体型时，光丝应留在对应外壳上。
- 测试帧中，用 `SkinnedMesh.getVertexPosition` 逐个变换原始三角面的三个顶点，再按重心坐标插值，对照预计算纹理中的加权结果。比较时扣除外移量。初版绑定模型与七段合成外形共 48 组状态，411,144 次数值比较的最大差小于 0.0001 毫米。该项仅验证预计算和逐点蒙皮的数值一致性，不能据此推断人体测量精度或像素误差。
- 独立 Chromium WebGL2 场景中，外壳使用一次绘制，光丝额外使用一次。隐藏光丝后绘制恢复到一次，释放两套光丝时几何数和纹理数各减少两个。

## 来源与许可

光丝路径由 ALTER EGO 为训练服绘制。投影到主模型后产生的坐标数据随模型以 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.zh-hans) 提供。请保留[完整上游署名及改作说明](../../apps/web/public/models/ATTRIBUTION.md)与[模型许可](../../apps/web/public/models/LICENSE-MODELS.md)。
