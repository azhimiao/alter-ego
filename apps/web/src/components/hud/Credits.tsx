import { atlas } from '@/lib/atlas'
export function Credits() {
  return (
    <div className="credits stack">
      <h3>身体图谱能说明什么</h3>
      <p>
        当前目录含 {atlas.length}{' '}
        个条目，包含参考结构、关节定位和部分周围神经。两种模型覆盖范围不同。分身左侧按人体自身定义，面对你时在屏幕右侧。位置来自数字图谱，不能代替体格检查、个人影像或实际神经活动测量。
      </p>
      <p>
        外壳、色彩、心跳与呼吸运动经过视觉化处理。心率和呼吸值用于节律演示，缺测时使用默认动画。剖切显示网格交线，结构间隙与单侧缺项来自图谱覆盖及配准差异。没有连接穿戴设备直播。
      </p>
      <h3>研究边界</h3>
      <p>
        自述、导入的日汇总和模拟记录会标注来源。假设旁的百分比用于排序，数值没有经过临床校准。状态链试算反映图上假定的联系，不等于身体反应。平行支线对照个人记录，在样本足够时提供回测。
      </p>
      <p>
        本应用帮助整理记录和提出可核对的问题，不能诊断、分诊、开药或评判医疗责任。紧急提示采用有限文字规则，可能漏报。若有紧急危险，请联系当地急救服务，中国大陆可拨
        120。
      </p>
      <h3>图谱来源与改作</h3>
      <p lang="en">
        Anatomy: BodyParts3D © The Database Center for Life Science (CC BY 4.0). Female organs: Human
        Reference Atlas 3D Reference Organs, HuBMAP (CC BY 4.0). Female body: MakeHuman (CC0). Modified by{' '}
        <a href="https://github.com/MervinR07/open-anatomy-3d" target="_blank" rel="noreferrer">
          open-anatomy-3d
        </a>{' '}
        (CC BY 4.0).
      </p>
      <p lang="ja">
        <a href="https://lifesciencedb.jp/bp3d/info_en/license/index.html" target="_blank" rel="noreferrer">
          BodyParts3D
        </a>
        , Copyright© 2008 ライフサイエンス統合データベースセンター licensed by CC表示－継承2.1 日本
      </p>
      <p lang="en">BodyParts3D - The Database Center for Life Science - CC-BY-SA 2.1 Japan</p>
      <p lang="en">
        <a
          href="https://github.com/Z-Anatomy/Models-of-human-anatomy/tree/6271cab1422c5b7baf7ee2a16ac21695da1bb295"
          rel="noreferrer"
          target="_blank"
        >
          Z-Anatomy - The libre 3D atlas of anatomy - CC-BY-SA 4.0
        </a>
      </p>
      <p>
        从 Z-Anatomy
        原曲线选取部分周围神经，重新配准并生成网格。结构详情标出的镜像实例供教学定位，不能用于判断左右差异。神经高亮线宽经过增强。
      </p>
      <p>
        ALTER EGO
        按原图谱补充、筛选与重新配准部分结构，制作合成体表、呼吸形变、简化网格与中英文目录。衍生模型遵循{' '}
        <a href="https://creativecommons.org/licenses/by-sa/4.0/" target="_blank" rel="noreferrer">
          CC BY-SA 4.0
        </a>
        。各数据集的条款、改动记录与校准局限随软件提供。
      </p>
    </div>
  )
}
