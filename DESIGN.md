---
name: "ALTER EGO · 珠光穹顶"
description: "银蓝分身承载观察，玻璃浮层呈现自述、记录与推演的来处。"
colors:
  blue: "#006ea9"
  deep: "#074c7a"
  current-mode: "#183753"
  action-start: "#087eb6"
  action-end: "#076ca9"
  action-hover: "#055e97"
  focus: "#168cc8"
  quiet-fill: "#f3f9fd"
  quiet-ink: "#185377"
  measured: "#116f9e"
  self-report: "#3f6583"
  mechanism: "#596a7b"
  inferred: "#7040ba"
  purple: "#6942b5"
  dispute-fill: "#f7f4ff"
  dispute-ink: "#6947ad"
  correction: "#096454"
  amber: "#985306"
  hotspot: "#e37527"
  history-shell: "#ffcd7a"
  danger: "#a43030"
  ink: "#132b43"
  muted: "#536b82"
  canvas: "#edf4f8"
  glass: "rgba(255, 255, 255, 0.76)"
  line: "rgba(58, 95, 128, 0.155)"
  quote: "rgba(234, 243, 249, 0.72)"
  paper: "#fff"
  sheet: "#fcfdfff5"
typography:
  wordmark:
    fontFamily: "'Sora Variable', sans-serif"
    fontSize: "20px"
    fontWeight: 650
    lineHeight: 1
    letterSpacing: "0.135em"
  headline:
    fontFamily: "'Sora Variable', 'Noto Sans SC', 'Microsoft YaHei', 'PingFang SC', system-ui, sans-serif"
    fontSize: "clamp(22px, 1.9vw, 29px)"
    fontWeight: 680
    lineHeight: 1.4
    letterSpacing: "-0.02em"
  title:
    fontFamily: "'Sora Variable', 'Noto Sans SC', 'Microsoft YaHei', 'PingFang SC', system-ui, sans-serif"
    fontSize: "20px"
    fontWeight: 670
    lineHeight: 1.4
    letterSpacing: "-0.02em"
  body:
    fontFamily: "'Sora Variable', 'Noto Sans SC', 'Microsoft YaHei', 'PingFang SC', system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.6
  paragraph:
    fontFamily: "'Sora Variable', 'Noto Sans SC', 'Microsoft YaHei', 'PingFang SC', system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.75
  action:
    fontFamily: "'Sora Variable', 'Noto Sans SC', 'Microsoft YaHei', 'PingFang SC', system-ui, sans-serif"
    fontSize: "13px"
    fontWeight: 600
    lineHeight: 1.46
  label:
    fontFamily: "'Sora Variable', 'Noto Sans SC', 'Microsoft YaHei', 'PingFang SC', system-ui, sans-serif"
    fontSize: "12px"
    fontWeight: 420
    lineHeight: 1.6
  evidence:
    fontFamily: "'Sora Variable', 'Noto Sans SC', 'Microsoft YaHei', 'PingFang SC', system-ui, sans-serif"
    fontSize: "11.5px"
    fontWeight: 550
    lineHeight: 1.4
  reading:
    fontFamily: "'Sora Variable', 'Noto Sans SC', 'Microsoft YaHei', 'PingFang SC', system-ui, sans-serif"
    fontSize: "clamp(16px, 1.38vw, 21px)"
    fontWeight: 590
    lineHeight: 1.9
    letterSpacing: "-0.025em"
rounded:
  option: "9px"
  field: "11px"
  action: "12px"
  quote: "13px"
  layer: "15px"
  popover: "17px"
  panel: "24px"
  sheet: "25px"
  modes: "30px"
  composer: "36px"
spacing:
  tight: "3px"
  filter: "6px"
  icon: "8px"
  group: "12px"
  stack: "16px"
  panel: "clamp(18px, 1.75vw, 27px)"
  inside: "clamp(18px, 2.15vw, 32px)"
  edge: "clamp(22px, 3.2vw, 68px)"
components:
  button-primary:
    textColor: "{colors.paper}"
    typography: "{typography.action}"
    rounded: "{rounded.action}"
    padding: "9px 15px"
  button-primary-hover:
    backgroundColor: "{colors.action-hover}"
    textColor: "{colors.paper}"
  button-quiet:
    backgroundColor: "{colors.quiet-fill}"
    textColor: "{colors.quiet-ink}"
    typography: "{typography.action}"
    rounded: "{rounded.action}"
    padding: "9px 15px"
  button-danger:
    backgroundColor: "{colors.danger}"
    textColor: "{colors.paper}"
    typography: "{typography.action}"
    rounded: "{rounded.action}"
    padding: "9px 15px"
  button-dispute:
    backgroundColor: "{colors.dispute-fill}"
    textColor: "{colors.dispute-ink}"
    typography: "{typography.action}"
    rounded: "{rounded.action}"
    padding: "9px 15px"
    width: "100%"
  button-add:
    backgroundColor: "rgba(255, 255, 255, 0.47)"
    textColor: "{colors.quiet-ink}"
    typography: "{typography.action}"
    rounded: "{rounded.action}"
    padding: "9px 15px"
    width: "100%"
  button-link:
    textColor: "{colors.blue}"
    padding: "0"
  field:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.field}"
    padding: "10px 12px"
    width: "100%"
  mode-nav:
    backgroundColor: "#ffffffb8"
    rounded: "{rounded.modes}"
    padding: "5px"
  mode-nav-current:
    backgroundColor: "{colors.current-mode}"
    textColor: "{colors.paper}"
    rounded: "{rounded.panel}"
    height: "38px"
  filter:
    backgroundColor: "rgba(234, 242, 247, 0.9)"
    textColor: "#436078"
    rounded: "{rounded.option}"
    padding: "5px 10px"
  filter-selected:
    backgroundColor: "#0b6ba4"
    textColor: "{colors.paper}"
  observation:
    backgroundColor: "{colors.glass}"
    textColor: "{colors.ink}"
    rounded: "{rounded.panel}"
    padding: "{spacing.panel}"
    width: "clamp(310px, 24.3vw, 384px)"
  quotation:
    backgroundColor: "{colors.quote}"
    textColor: "{colors.ink}"
    typography: "{typography.paragraph}"
    rounded: "{rounded.quote}"
    padding: "12px 14px"
  evidence:
    textColor: "{colors.measured}"
    typography: "{typography.evidence}"
  evidence-inferred:
    textColor: "{colors.inferred}"
  evidence-mechanism:
    textColor: "{colors.mechanism}"
  evidence-self-report:
    textColor: "{colors.self-report}"
  composer:
    backgroundColor: "#fffffff2"
    rounded: "{rounded.composer}"
    padding: "7px 9px 7px 13px"
    height: "clamp(56px, 6.8vh, 67px)"
  dialog:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sheet}"
    padding: "0"
---

# Design System: ALTER EGO · 珠光穹顶

## Overview

**Creative North Star: "珠光穹顶"**

弧顶和脚下的反射环给分身一个稳定的位置。银蓝表面显出身体的体积，暖色小圆点把视线带到当事人说起的部位。转动或放大时，标记跟着身体走，文字留在可读的位置。

记录保留说话者的原句。日期、来源和单位贴近内容，研究假设另用线型标明。进入长文、录入或只读摘要时，底色变实，使用者可以逐行核对资料。

**Key Characteristics:**

- 银蓝分身、珠白弧顶和同心底座构成连续空间。
- 透明面板用亮边和淡投影分层，正文区用细线与留白分组。
- 中文短句配等宽数字，实测、自述、假设和机制分别标记。

## Colors

### Primary

交互蓝（`blue`）用于链接和当前读数，深蓝（`deep`）用于分段选择。导航的当前项用深海蓝（`current-mode`），提交动作用斜向蓝色渐变（120°，`action-start` 至 `action-end`）。焦点蓝（`focus`）单独画在控件外侧。

### Secondary

| 证据标签 | 标记与颜色 | 阅读方式 |
| --- | --- | --- |
| 本人自述、演示自述 | 空心圆（7px，`self-report`） | 与引号内的原句一起读 |
| 实测或导入 | 蓝色实线（`measured`） | 配合来源、口径与日期核对 |
| 推演假设 | 紫色虚线（`inferred`） | 有权重时与标签同列，反例入口沿用浅紫 |
| 通用机制 | 灰蓝点线（`mechanism`） | 表示研究背景，保留查阅入口 |

**The Evidence Rule.** 来源同时用中文与形状表达。普通“记录”也用蓝色实线，判断含义要读标签。

### Tertiary

暖橙（`hotspot`）定位叙述中的部位。存档分身用浅金（`history-shell`），跨期表中存档列用琥珀色（`amber`）。情景试算用紫色虚边和文字。青绿（`correction`）用于试算说明与已修正提示，深红（`danger`）用于重置确认。

### Neutral

深墨蓝（`ink`）承载正文，灰蓝（`muted`）承载辅助说明。珍珠白玻璃（`glass`）覆在场景上，淡蓝引文底（`quote`）衬托原句。分隔线（`line`）只划分相邻内容。录入和长文优先使用近白对话框（`sheet`）与白色字段（`paper`）。

## Typography

拉丁字母与数字优先使用本地 Sora Variable。中文按 Noto Sans SC、Microsoft YaHei、PingFang SC 和系统字体依次回退。根节点关闭字体合成，启用 `tabular-nums`。中文保留自然字距。

| 角色 | 使用位置 |
| --- | --- |
| `wordmark` | 仅用于 ALTER EGO 字标，和双椭圆图形一起出现 |
| `headline` / `title` | 观察标题随视口缩放，普通二级标题保持紧凑。弹窗标题字重微降（650） |
| `body` / `paragraph` | 控件和短文本采用基础行高，叙述段落留出更大的行间空隙 |
| `action` / `label` / `evidence` | 分别用于操作、辅助说明和带图形的证据短标 |
| `reading` | 近期数值突出显示，单位用较小的正体字（10px），与数值共基线 |

**The Reading Rule.** 先显示可核对的数字和单位，再给日期和来源。各项日期不同就逐项标注，共用日期才合并到底行。

## Layout

- **桌面工作台**占满动态视口（100dvh）。顶栏和底部操作区分别预留 `clamp(73px, 9.4vh, 110px)` 与 `clamp(116px, 15.3vh, 154px)`。图层工具宽 `clamp(168px, 13.25vw, 214px)`，观察面板沿另一侧对齐。侧栏内容独立滚动，保留中间的取景空间。
- **间距**按内容关系选择。数字与单位用 `tight`，图标与操作文字用 `icon`，同组工具用 `group`，对话框内各段用 `stack`。外边距、观察面板内距和弹窗内距分别取 `edge`、`panel`、`inside`。
- **中等宽度**逐步缩短工具文字，收紧左右栏。在 761–910px 宽度内，图层栏与观察栏分别收至 128px 和 270px。低高度另行收紧上下留白。
- **紧凑视口**在宽度不超过 760px **或**高度不超过 540px 时启用。图层和相机工具分列两侧，正文由“当前观察”等入口展开。常规竖屏底板上限为 `min(77dvh, 100dvh - 顶栏高度)`，底部照顾安全区。高度不超过 540px 且宽度至少 541px 时，详情靠右展开。
- **只读摘要**按自身容器宽度排版。模型与正文比例由 43∶57 调至 36∶64（≤1020px），再转单列（≤780px）。打印时恢复白底和自然分页，去掉弹窗外壳与投影。

## Elevation & Depth

**The Glass Rule.** 让浮在场景上的整组工具共享一块玻璃。面板内的引文、指标和列表依靠底色、间距与分隔线区分。

- **悬浮层**用白色内边与淡蓝灰外轮廓（各 1px），背景模糊（21px）并轻微提高饱和度（1.18）。`--shadow` 叠加远近两层投影和顶部内高光。
- **输入栏**比两侧面板更实，聚焦时整条边缘转蓝。**标准对话框**在半透明深蓝遮罩上使用更宽的投影，遮罩模糊（5px）。外形编辑保留清晰的分身预览。
- **三维材质**以运行时着色为准。表壳使用清漆（0.9）、粗糙度（0.29）、金属度（0.34）与视角相关的边光。历史表壳透明度目标为 0.61。神经专层保留深蓝结构与蓝色自发光，自选系统中的神经可呈暖金色。体表装饰光轨与可选解剖网格分开。

## Shapes

字标图形由两条交叉椭圆与一个中心点组成。工具图标使用细线（描边宽度 1.75），圆形独立按钮保留中文可访问名称。长条导航和录入栏用胶囊形，面板、弹窗、引文和字段依次按用途选取对应的圆角。可切换图层以浅蓝底、描边和选中态文字共同标明。

## Components

- **导航与选择**沿用 `aria-current="page"` 表示所在模式，图层、姿态和筛选用 `aria-pressed`。主导航当前项深底白字，分段控件在灰蓝底上以白色选项和浅影表示选中。
- **按钮**常规最小高度为 39px，观察面板的通栏主操作为 44px。浅蓝次要按钮用于取消或查看详情，紫色按钮用于提出反例，虚线按钮用于新增或封存。悬停加深主操作，按下时一般下移 1px。常规禁用透明度为 0.54。
- **输入**将自然语言录入、语音与发送留在同一条内。空白或正在发送时禁用发送，中文组词期间按回车不会提交。普通表单字段聚焦时改为蓝边并加浅蓝外晕。通用键盘焦点使用外移 3px 的 3px 实线环。
- **观察面板**并列展示部位与感受，在浅底引文区保留原文、来源和日期。近期记录最多展示三项。无记录时提供导入入口，跨期对照中单边缺失用“—”表示。
- **空间定位**让热点随三维锚点投影。空间不足时标签换侧或下移，紧凑布局去掉折线。历史对照分别标明存档与当前，未来情景隐藏局部症状标记。
- **动效**让操作结果容易追踪。按钮过渡 180ms，菜单下落 200ms，弹窗从下方 6px 处淡入 250ms。镜头用阻尼弹簧接近目标，图层透明度渐变。减弱动效时直接到位，保留选中态与定位结果。

维护时先核对 [基础样式](apps/web/src/app/global.css)、[面板](apps/web/src/app/panels.css)、[弹窗](apps/web/src/app/dialogs.css) 和 [断点](apps/web/src/app/responsive.css)。三维表壳以 [材质实现](apps/web/src/components/scene/shading.ts) 的最终赋值为准。更新页首参数时同步核对 [组件预览与扩展参数](.impeccable/design.json)。预览色阶只供比较明度。

## Do's and Don'ts

- **Do** 让原句、日期与来源相邻，演示档案在数据旁标明模拟来源。
- **Do** 在窄屏和低矮横屏分别检查热点、工具与展开后的正文。
- **Do** 在减弱动效时核对选中状态、定位和键盘焦点。
- **Don't** 把机制或推演画成个人实测结果，或给缺失的读数补零。
- **Don't** 把装饰光轨当作可选神经结构，或用热点颜色表示诊断。
- **Don't** 把字标的宽字距移植到连续中文正文。
