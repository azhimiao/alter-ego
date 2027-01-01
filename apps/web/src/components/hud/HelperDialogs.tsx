'use client'
import { useEffect, useState } from 'react'
import {
  ArrowUpRight,
  ChevronRight,
  Download,
  Info,
  MonitorSmartphone,
  MousePointer2,
  PersonStanding,
  RotateCcw,
  ShieldCheck,
  Trash2,
} from 'lucide-react'
import { useDesk } from '@/lib/desk'
import { useExplorer } from '@/lib/explorer'
import { atlas, bodyHeight, defaultShape, type Shape } from '@/lib/atlas'
import { message } from '@/lib/api'
import { Credits } from './Credits'
import PhotoFit, { type FitResult } from '../data/PhotoFit'

import { isCompanionDevice } from '../mobile/PhoneNav'
function Settings() {
  const { data, profile, open, pending, reduce, setReduce, close, update, mini } = useDesk()
  const s = data.settings
  const [gate, confirm] = useState(false)
  const [input, write] = useState('')
  const exact = data.demo ? '重置演示' : '清空我的档案'
  const [err, error] = useState('')
  async function reset() {
    try {
      await update('reset', { confirmation: input })
      // Clear every transient before loading the new profile.
      close()
      location.reload()
    } catch (e) {
      error(message(e))
    }
  }
  return (
    <div className="stack">
      <div className="noteBar">
        <ShieldCheck size={20} />
        <div>
          <b>{data.demo ? '演示档案 · 模拟记录' : '个人档案'}</b>
          {isCompanionDevice() ? (
            <p>安卓临时演示仅使用合成资料。结束电脑端手机连接后清除。</p>
          ) : (
            <p>
              两个档案独立保存于这台电脑。目前使用
              {s.protection === 'windows-dpapi' ? ' Windows 当前账户保护' : '本机开发存储'}
              。关闭启动器会断开浏览器连接。
            </p>
          )}
        </div>
      </div>
      <div className="settingList">
        {!mini && !isCompanionDevice() && (
          <button
            onClick={() => {
              const w = window.open(
                location.origin + '/',
                'alterEgoPhone',
                'popup=yes,width=390,height=844,resizable=yes',
              )
              if (!w) error('浏览器拦截了预览窗口。允许本机弹窗后再试。')
              else w.focus()
            }}
          >
            <MonitorSmartphone />
            手机预览<small>同一档案</small>
            <ArrowUpRight />
          </button>
        )}
        <button onClick={() => open('shape')}>
          <PersonStanding />
          分身外观 <small>{data.shape.sex === 'female' ? '女性' : '男性'}参考模型</small>
          <ChevronRight />
        </button>
        <label>
          <MonitorSmartphone />
          减少动态效果
          <input type="checkbox" checked={reduce} onChange={(e) => setReduce(e.target.checked)} />
        </label>
        <button onClick={() => open('guide')}>
          <MousePointer2 />
          操作指南
          <ChevronRight />
        </button>
        <button onClick={() => open('legal')}>
          <Info />
          研究界限与来源
          <ChevronRight />
        </button>
      </div>
      <div className="simpleFacts">
        <h3>本机引擎</h3>
        <div>
          <span>中文线索提取</span>
          <strong>
            {s.llm.available ? s.llm.model : '规则解析'}
            {s.llm.loaded ? ' · 已载入' : ''}
          </strong>
        </div>
        <div>
          <span>语音听写</span>
          <strong>{s.speech.available ? s.speech.model : '不可用'}</strong>
        </div>
        <div>
          <span>参考图谱</span>
          <strong>{atlas.filter((r) => r[data.shape.sex]).length} 个可用目录项</strong>
        </div>
        <p className="hint">分身、录音识别和 OCR 在本机运行。点击文献来源时，浏览器会访问对应网站。</p>
      </div>
      {!isCompanionDevice() && (
        <div className="ruleNote">
          <a className="link" href={'/api/' + profile + '/export'} download>
            <Download size={15} />
            导出本档案 JSON
          </a>
          <p>
            这是可阅读的明文副本，含日记与报告原文，不含照片或分享密钥。请妥善保存。穿戴数据入口不能还原整份档案。
          </p>
        </div>
      )}
      {gate ? (
        <div className="dangerZone">
          <p>
            将删除此档案中的自述、报告、照片、就诊、计划与存档，并撤销已有链接。此操作无法撤销。输入「{exact}
            」继续。
          </p>
          <input
            className="field"
            value={input}
            onChange={(e) => write(e.target.value)}
            aria-label="确认文字"
            autoComplete="off"
          />
          <div className="actionRow">
            <button className="quiet" onClick={() => confirm(false)}>
              取消
            </button>
            <button className="danger" disabled={pending || input !== exact} onClick={reset}>
              确认{exact}
            </button>
          </div>
          {err && <p className="failure">{err}</p>}
        </div>
      ) : (
        <button className="link warn self-start" onClick={() => confirm(true)}>
          {data.demo ? <RotateCcw size={15} /> : <Trash2 size={15} />}
          {exact}
        </button>
      )}
    </div>
  )
}
function ShapeView() {
  const { shapeOverride, data, update, close, pending, setMode, read, announce } = useDesk()
  const [draft, change] = useState<Shape>(data.shape)
  const [err, error] = useState('')
  const [compare, before] = useState(false)
  const [preparing, busy] = useState(false)
  const [yaw, turn] = useState<'front' | 'left' | 'back'>('front')
  const [pose, gesture] = useState<'rest' | 'open' | 'reach'>('rest')
  useEffect(() => {
    const old = useExplorer.getState().view
    const control = useExplorer.getState()
    control.home(true)
    return () => {
      useExplorer.setState({ view: old })
      shapeOverride(null)
    }
  }, [shapeOverride])
  useEffect(() => {
    const id = requestAnimationFrame(() => {
      const height = draft.height && draft.height >= 120 && draft.height <= 230 ? draft.height : null
      shapeOverride(compare ? { ...defaultShape, sex: draft.sex } : { ...draft, height })
    })
    return () => cancelAnimationFrame(id)
  }, [draft, compare, shapeOverride])
  const preview = async (front: File, side: File | null) => {
    const blob = new Blob(side ? [front, side] : [front], { type: 'application/octet-stream' })
    return read<FitResult>('fit-photos?consent=true&frontBytes=' + front.size, blob)
  }
  async function exportBody() {
    busy(true)
    error('')
    try {
      const module = await import('../scene/exportAvatar')
      await module.saveBody(draft)
      announce('已请求下载着装外形文件，文件含个人外形比例，请妥善保管。')
    } catch (e) {
      error(message(e))
    } finally {
      busy(false)
    }
  }
  const valid =
    draft.height == null || (draft.height >= 120 && draft.height <= 230 && Number.isInteger(draft.height))
  async function submit() {
    try {
      await update('appearance', { shape: draft })
      close()
      requestAnimationFrame(() => {
        setMode('home')
        useExplorer.getState().set({ gesture: pose })
        announce(draft.sections?.length ? '已保存照片外形。进入解剖层会使用标准图谱。' : '分身外观已保存')
      })
    } catch (e) {
      error(message(e))
    }
  }
  return (
    <div className="stack shapeEditor">
      <div className="segmented">
        {(['female', 'male'] as const).map((t) => (
          <button aria-pressed={draft.sex === t} key={t} onClick={() => change({ ...draft, sex: t })}>
            {t === 'female' ? '女性参考' : '男性参考'}
          </button>
        ))}
      </div>
      <PhotoFit
        value={draft.sections || []}
        demo={data.demo}
        onPreview={preview}
        onSample={data.demo ? () => read<FitResult>('fit-example', {}) : undefined}
        onApply={(sections) => {
          before(false)
          change((old) => ({ ...old, sections }))
        }}
      />
      <div className="shapeAngles">
        <div className="segmented" aria-label="预览方向">
          {(['front', 'left', 'back'] as const).map((side, i) => (
            <button
              key={side}
              type="button"
              aria-pressed={yaw === side}
              onClick={() => {
                turn(side)
                useExplorer.getState().orient(side)
              }}
            >
              {['正面', '侧面', '背面'][i]}
            </button>
          ))}
        </div>
        <button className="quiet" onClick={() => before(!compare)} aria-pressed={compare}>
          {compare ? '看当前外形' : '看原始比例'}
        </button>
      </div>
      <div className="segmented" aria-label="动作预览">
        {(['rest', 'open', 'reach'] as const).map((v, i) => (
          <button
            key={v}
            aria-pressed={pose === v}
            onClick={() => {
              gesture(v)
              useExplorer.getState().set({ gesture: v })
            }}
          >
            {['自然站立', '双臂舒展', '抬手'][i]}
          </button>
        ))}
      </div>
      <label className="controlLabel">
        身高标尺 · 厘米
        <input
          className="field"
          type="number"
          value={draft.height ?? ''}
          min={120}
          max={230}
          step={1}
          placeholder={'图谱比例 ' + Math.round(bodyHeight(draft.sex) * 100)}
          onChange={(e) => change({ ...draft, height: e.target.value ? Number(e.target.value) : null })}
        />
      </label>
      {(['build', 'posture'] as const).map((k, i) => (
        <label key={k} className="controlLabel">
          <span className="rowBetween">
            {i ? '整体姿态' : '外观宽度'}{' '}
            <span className="tiny">
              {draft[k] === 0 ? '参考值' : (draft[k] > 0 ? '+' : '') + Math.round(draft[k] * 100)}
            </span>
          </span>
          <input
            type="range"
            min={-1}
            max={1}
            step={0.05}
            value={draft[k]}
            onChange={(e) => change({ ...draft, [k]: e.target.valueAsNumber })}
          />
        </label>
      ))}
      <p className="hint">个人外形仅用于体表。进入解剖视图时恢复标准图谱，内部结构不随外形缩放。</p>
      {!isCompanionDevice() && (
        <button className="link" type="button" onClick={exportBody} disabled={preparing || !valid}>
          <Download size={14} />
          {preparing ? '正在生成三维外形…' : '导出当前着装外形 · GLB'}
        </button>
      )}
      {err && <p className="failure">{err}</p>}
      <div className="actionRow saveAppearance">
        <button
          className="quiet"
          onClick={() => {
            before(false)
            change({ ...defaultShape, sex: draft.sex })
          }}
        >
          恢复默认
        </button>
        <button className="primary" onClick={submit} disabled={pending || !valid || preparing}>
          保存外观
        </button>
      </div>
    </div>
  )
}
export default function HelperDialogs() {
  const { route, notice, close, open, mini } = useDesk()
  if (route?.type === 'settings') return <Settings />
  if (route?.type === 'shape') return <ShapeView />
  if (route?.type === 'legal') return <Credits />
  if (route?.type === 'alert' && notice)
    return (
      <section className="urgent stack" role="alert">
        <h3>{notice.title}</h3>
        <p>{notice.message}</p>
        <a href={notice.url} target="_blank" rel="noreferrer" className="link">
          {notice.source}
          <ArrowUpRight size={16} />
        </a>
        <p className="hint">已暂停这次推演。这段输入没有写入日记。</p>
        <button className="quiet" onClick={close}>
          关闭提示
        </button>
      </section>
    )
  return (
    <div className="stack">
      {mini ? (
        <>
          <h3>先看看你的分身</h3>
          <p>单指拖动旋转，双指缩放。点身体可以查看结构。左右以分身自身为准。用「回到全身」复位视角。</p>
          <div className="hotkeys">
            <div>
              <b>探索</b>
              <span>选图层、动作和镜头。打开结构目录可以按名称查找，剖切工具可以查看内部。</span>
            </div>
            <div>
              <b>身心助手</b>
              <span>
                可以说「今天开会时有点紧张，左肩发紧」。在对话设置里选择是否参考身体记录。整理后确认的文字才会写入日记。
              </span>
            </div>
            <div>
              <b>更多</b>
              <span>在身心回路查看线索，或按日期查历史日记。「记录感受」会直接保存自述。</span>
            </div>
          </div>
          {isCompanionDevice() && <p>安卓临时演示只用合成资料。导出、外部链接和打印请使用桌面版。</p>}
        </>
      ) : (
        <>
          <h3>一句话开始</h3>
          <p>点「身心助手」先聊聊。只有确认后的文字会写入日记。底部快捷输入框可直接记录自述或查询结构。</p>
          <div className="hotkeys">
            {[
              ['拖动 · 方向键', '旋转分身，左右以分身自身为准'],
              ['滚轮 · 双指 · ＋ / −', '缩放，可用右键或按住 Shift 拖动平移'],
              ['1 / 2 / 3 / 4', '体表、肌骨、神经、内脏'],
              ['0 / Esc', '重置视角或退出当前操作'],
              ['/', '跳到感受输入框'],
              ['结构目录', '按中英文或拉丁名搜索，点击进入近景'],
              ['剖切工具', '切换三平面，拖动切面，翻转保留侧'],
            ].map(([a, b]) => (
              <div key={a}>
                <b>{a}</b>
                <span>{b}</span>
              </div>
            ))}
          </div>
          <p className="hint">
            有兼容头显和 WebXR 浏览器时，解剖工具下方会出现进入 VR 的按钮。感到不适请立即退出并坐稳。
          </p>
        </>
      )}
      <button className="quiet" onClick={() => open('legal')}>
        模型和研究边界
        <ChevronRight size={15} />
      </button>
    </div>
  )
}
