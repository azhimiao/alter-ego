'use client'
import { useEffect, useMemo, useState } from 'react'
import {
  ArrowUpRight,
  ChevronRight,
  CircleHelp,
  Eye,
  EyeOff,
  Focus,
  Glasses,
  Layers,
  ListFilter,
  Plus,
  Minus,
  RotateCcw,
  Scan,
  Search,
  Slice,
  UserRound,
  UsersRound,
  X,
} from 'lucide-react'
import {
  anchors,
  atlas,
  bodyHeight,
  byKey,
  layers,
  systemLabels,
  views,
  zoneInfo,
  type Direction,
  type Layer,
  type Entry,
  type Sex,
} from '@/lib/atlas'
import { useExplorer } from '@/lib/explorer'
import { useDesk } from '@/lib/desk'
import { Reference, Tool } from '../hud/Common'
import { canEnterXR, enterXR } from './immersive'

export const keys = Object.keys(layers) as Layer[]
const systems = Object.keys(systemLabels)
const planeNames = { x: '矢状面', z: '冠状面', y: '横断面' }
const axes = ['x', 'z', 'y'] as const

function PartsList({ sex }: { sex: Sex }) {
  const [term, filter] = useState('')
  const [group, setGroup] = useState('all')
  const { view, locate, set } = useExplorer()
  const { showDetail, mini } = useDesk()
  const all = useMemo(() => atlas.filter((a) => a[sex]), [sex])
  const found = all.filter(
    (a) =>
      (group === 'all' || group === a.system) &&
      [a.label, a.key, a.latin, a.en, ...a.aliases]
        .join(' ')
        .toLocaleLowerCase()
        .includes(term.trim().toLowerCase()),
  )
  const pick = (entry: Entry) => {
    locate(entry.key)
    if (mini) {
      set({ picking: false, inspect: true })
      showDetail(false)
    }
  }
  return (
    <div className="partsList">
      <div className="listFind">
        <Search size={17} />
        <input
          aria-label="搜索结构"
          type="search"
          placeholder="中文、英文或拉丁名"
          value={term}
          onChange={(e) => filter(e.target.value)}
        />
      </div>
      <div className="filterRow">
        {['all', ...systems].map((key) => (
          <button key={key} aria-pressed={key === group} onClick={() => setGroup(key)}>
            {key === 'all' ? '全部' : systemLabels[key]}
          </button>
        ))}
      </div>
      <div className="catalogInfo">
        {found.length} 个结构与定位项<span>{sex === 'female' ? '女性' : '男性'}参考模型</span>
      </div>
      <div className="catalogList" key={term + group}>
        {found.map((a) => (
          <button key={a.key} aria-pressed={a.key === view.focus} onClick={() => pick(a)}>
            <div>
              <strong>{a.label}</strong>
              <small>{a.en}</small>
            </div>
            <ChevronRight size={15} />
          </button>
        ))}
        {!found.length && <p className="muted">没有匹配项，换一个名称或选择全部系统。</p>}
      </div>
    </div>
  )
}

function SliceTools({ sex }: { sex: Sex }) {
  const { view, set, slice, orient } = useExplorer()
  const { split } = view
  const axis = split?.axis || 'y'
  const h = bodyHeight(sex)
  const [lo, hi] = axis === 'x' ? [-0.42, 0.42] : axis === 'z' ? [-0.2, 0.25] : [0.01, h - 0.01]
  const [n, p] = axis === 'x' ? ['右', '左'] : axis === 'z' ? ['后', '前'] : ['足', '头']
  return (
    <div className="cutTools">
      <div className="segmented">
        {axes.map((k) => (
          <button key={k} aria-pressed={split?.axis === k} onClick={() => slice(k, sex)}>
            {planeNames[k]}
          </button>
        ))}
      </div>
      {split && (
        <>
          <label className="cutValue">
            切面位置 <strong>{(split.offset * 1000).toFixed(0)} mm</strong>
          </label>
          <div className="cutSlide">
            {n}
            <input
              aria-label="切面位置"
              type="range"
              min={lo}
              max={hi}
              step=".001"
              value={split.offset}
              onChange={(e) => set({ split: { ...split, offset: e.target.valueAsNumber } })}
            />
            {p}
          </div>
          <div className="actionRow">
            <button
              className="quiet"
              onClick={() => {
                orient(
                  (split.flip ? { x: 'left', y: 'top', z: 'front' } : { x: 'right', y: 'bottom', z: 'back' })[
                    axis
                  ] as Direction,
                )
                set({ split: { ...split, flip: !split.flip } })
              }}
            >
              翻转保留侧
            </button>
            <button
              className="quiet"
              onClick={() => {
                slice(null, sex)
                orient('front')
                set({ systems: [] })
              }}
            >
              退出剖切
            </button>
          </div>
          <p className="hint">彩线是静息网格的交线。位置以参考图谱原点为准，不能作为个人影像或尺寸测量。</p>
        </>
      )}
    </div>
  )
}

export function AtlasTools() {
  const { data, open, announce, mode, ghost, showDetail } = useDesk()
  const { view, set, home, layer, orient } = useExplorer()
  const [section, tab] = useState<'parts' | 'display' | 'cut'>(view.catalogTab || 'parts')
  const [xr, allowXR] = useState(false)
  const [entering, busy] = useState(false)
  useEffect(() => {
    void canEnterXR().then(allowXR)
  }, [])
  function explore(value: boolean, cut = false) {
    if (value) tab(cut ? 'cut' : 'parts')
    set({ picking: value, portrait: false })
    showDetail(false)
    if (!value && view.split) {
      home()
      set({ picking: false })
    }
  }
  function headset() {
    busy(true)
    void enterXR({
      sex: data.shape.sex,
      layer: view.layer,
      regionId: view.focus,
      onExit: () => busy(false),
    }).catch((e) => {
      busy(false)
      announce(e instanceof Error ? e.message : '未能进入头显查看。')
    })
  }
  if (ghost) return null
  if (view.picking)
    return (
      <aside className="catalog glass" aria-label="解剖工具">
        <div className="subhead">
          <h2>解剖图谱</h2>
          <Tool label="收起解剖工具" onClick={() => explore(false)}>
            <X />
          </Tool>
        </div>
        <div className="catalogTabs">
          {(
            [
              ['parts', '结构目录'],
              ['display', '显隐'],
              ['cut', '剖切'],
            ] as const
          ).map(([k, t]) => (
            <button key={k} aria-pressed={k === section} onClick={() => tab(k)}>
              {t}
            </button>
          ))}
        </div>
        {section === 'parts' && <PartsList sex={data.shape.sex} />}
        {section === 'cut' && <SliceTools sex={data.shape.sex} />}
        {section === 'display' && (
          <div className="displayTools">
            <p className="tiny">任意叠加不同系统，点击实体可定位。</p>
            {systems
              .filter((k) => k !== 'joints')
              .map((k) => {
                const chosen =
                  view.systems.length > 0
                    ? view.systems.includes(k)
                    : k === 'skin' ||
                      (view.layer === 'muscle' && ['muscles', 'skeleton'].includes(k)) ||
                      (view.layer === 'neural' && k === 'nerves') ||
                      (view.layer === 'visceral' && ['vessels', 'organs'].includes(k))
                const toggle = () => {
                  const current = view.systems.length
                    ? view.systems
                    : {
                        surface: ['skin'],
                        muscle: ['skin', 'muscles', 'skeleton'],
                        neural: ['skin', 'nerves'],
                        visceral: ['skin', 'vessels', 'organs'],
                      }[view.layer]
                  const next = chosen ? current.filter((x) => x !== k) : [...current, k]
                  if (!next.length) {
                    announce('至少保留一个系统。')
                    return
                  }
                  set({ systems: next, isolate: false })
                }
                return (
                  <button className="displayChoice" aria-pressed={chosen} key={k} onClick={toggle}>
                    {chosen ? <Eye size={16} /> : <EyeOff size={16} />} {systemLabels[k]}{' '}
                    <span>{chosen ? '可见' : '隐藏'}</span>
                  </button>
                )
              })}
            <label className="skinRange">
              体表不透明度 <b>{Math.round(view.skinAlpha * 100)}%</b>
              <input
                type="range"
                min={0}
                max={1}
                step={0.01}
                value={view.skinAlpha}
                onChange={(e) => set({ skinAlpha: e.target.valueAsNumber })}
              />
            </label>
            <button className="quiet w-full" onClick={() => layer(view.layer)}>
              恢复图层默认值
            </button>
          </div>
        )}
        <div className="catalogFoot">
          <span>分身视角</span>
          <div>
            {(['front', 'back', 'left', 'right', 'top', 'bottom'] as Direction[]).map((d) => (
              <button
                key={d}
                onClick={() => orient(d)}
                aria-pressed={view.direction === d && Math.abs(view.turn) < 0.01}
              >
                {views[d][0]}
              </button>
            ))}
          </div>
        </div>
      </aside>
    )
  return (
    <aside className={'atlasTools ' + (mode !== 'home' ? 'slim' : '')}>
      <div className="layerGroup glass">
        <div className="layerTop">
          <Layers size={16} />
          <h2>透视图层</h2>
        </div>
        <div className="layerList">
          {keys.map((k, i) => {
            return (
              <button
                key={k}
                title={layers[k] + '（' + (i + 1) + '）'}
                aria-label={layers[k]}
                aria-pressed={view.layer === k}
                onClick={() => layer(k)}
              >
                <div className={'layerArt layerArt-' + k}>
                  <img src={'/space/layer-' + k + '.webp'} alt="" draggable={false} />
                </div>
                <span>{layers[k]}</span>
                <i />
              </button>
            )
          })}
        </div>
        <div className="atlasBottom">
          <button onClick={() => explore(true)} aria-label="打开解剖图谱">
            <ListFilter size={16} />
            结构目录
            <ChevronRight size={14} />
          </button>
          <button onClick={() => explore(true, true)} aria-label="剖切工具">
            <Slice size={16} />
            剖切工具
            <ChevronRight size={14} />
          </button>
          <button onClick={() => open('shape')} aria-label="照片建模与分身外观">
            <Scan size={16} />
            照片建模
            <ChevronRight size={14} />
          </button>
        </div>
      </div>
      {view.layer === 'surface' && mode === 'home' && !view.zoomed && (
        <div className="poseStrip glass" aria-label="动作">
          {(['rest', 'open', 'reach'] as const).map((pose, i) => (
            <button
              key={pose}
              aria-pressed={(view.gesture || 'rest') === pose}
              title={['自然站立', '双臂舒展', '抬起左手'][i]}
              onClick={() => set({ gesture: pose })}
            >
              {['自然', '展臂', '抬手'][i]}
            </button>
          ))}
        </div>
      )}
      {xr && (
        <button onClick={headset} className="aux glass" disabled={entering}>
          <Glasses size={17} />
          {entering ? '头显查看中' : '进入 VR'}
        </button>
      )}
    </aside>
  )
}

export function StructureInfo({ id }: { id: string }) {
  const { view, set, orient, home, locate } = useExplorer()
  const { open, data, mini, showDetail } = useDesk()
  const revealModel = () => {
    if (mini) showDetail(false)
  }
  const a = anchors[id]
  if (!a) return null
  const matched = byKey[id]
  const zone = zoneInfo(id)
  const related = a.meshes
    .map((k) => byKey[k])
    .filter(Boolean)
    .filter((e) => e[data.shape.sex] && e.key !== id)
  const group = matched
    ? atlas
        .filter(
          (e) =>
            e[data.shape.sex] &&
            e.system === matched.system &&
            e.layer === matched.layer &&
            e.key !== id &&
            e.side === matched.side,
        )
        .slice(0, 6)
    : related
  return (
    <section className="structurePanel">
      <div className="subhead">
        <h2>{a.label}</h2>
        <Tool
          label="返回全身"
          onClick={() => {
            home(true)
            set({ picking: false })
            revealModel()
          }}
        >
          <X />
        </Tool>
      </div>
      {(a.en || a.latin) && (
        <p className="anatomyName">
          {a.en}
          {a.latin && a.latin !== a.en && <em>{a.latin}</em>}
        </p>
      )}
      <div className="infoInline">
        <span>{a.side === 'left' ? '分身左侧' : a.side === 'right' ? '分身右侧' : '不分侧'}</span>
        <span>{a.system ? systemLabels[a.system] : layers[a.layer]}</span>
        <span>{a.meshes.length} 个关联网格</span>
      </div>
      {a.mirrored && <p className="hint teachingMirror">图谱作者的镜像教学实例，不能用于左右差异比较。</p>}
      {a.system === 'nerves' && (
        <p className="hint neuroHint">蓝色描边便于观察细小神经，线宽不能用来测量直径。图谱未覆盖所有分支。</p>
      )}
      <div className="actionRow">
        <button
          className="primary"
          disabled={!a.meshes.length}
          onClick={() => {
            revealModel()
            set({
              isolate: !view.isolate,
              zoomed: true,
              systems: [],
              hidden: [],
              zoom: 1,
              panX: 0,
              panY: 0,
              seq: view.seq + 1,
            })
          }}
        >
          <Focus size={16} />
          {view.isolate ? '恢复周围结构' : '单独显示'}
        </button>
        <button
          className="quiet"
          onClick={() => {
            orient(view.direction === 'back' ? 'front' : 'back')
            revealModel()
          }}
        >
          <RotateCcw size={16} />
          翻面
        </button>
      </div>
      {group.length > 0 && (
        <div className="anatomyRelated">
          <h3>{matched ? '同系统结构' : '相关结构'}</h3>
          <div className="filterRow">
            {group.map((r) => (
              <button
                key={r.key}
                onClick={() => {
                  locate(r.key)
                  set({ inspect: true })
                  revealModel()
                }}
              >
                {r.label}
              </button>
            ))}
          </div>
        </div>
      )}
      <div className="ruleNote">
        <h3>{zone.heading}</h3>
        <p>{zone.description}</p>
        <Reference id={zone.source} />
      </div>
      <button className="quiet w-full" onClick={() => open('legal')}>
        图谱来源与标定说明
        <ArrowUpRight size={15} />
      </button>
    </section>
  )
}

export function CameraTools() {
  const { scale, home, view, set, orient } = useExplorer()
  const { open, data, mode, setMode, setTime, selectGhost, ghost, announce } = useDesk()
  const face = (d: Direction) => {
    orient(d)
  }
  return (
    <div className="cameraTools glass">
      {mode === 'home' &&
        view.layer === 'surface' &&
        !view.picking &&
        !view.zoomed &&
        !view.systems.length &&
        !ghost && (
          <button
            className="portraitToggle"
            aria-label={view.portrait ? '全身视角' : '上身特写'}
            title={view.portrait ? '全身视角' : '上身特写'}
            aria-pressed={!!view.portrait}
            onClick={() =>
              set({
                portrait: !view.portrait,
                direction: 'front',
                pose: 0,
                turn: view.portrait ? 0 : -0.12,
                panX: 0,
                panY: 0,
                zoom: 1,
                seq: view.seq + 1,
              })
            }
          >
            <UserRound size={15} />
            <span>{view.portrait ? '全身' : '特写'}</span>
          </button>
        )}
      <Tool label="缩小" onClick={() => scale(0.82)}>
        <Minus />
      </Tool>
      <Tool
        label="复位视角"
        onClick={() => {
          home()
          set({ markers: ghost ? [] : view.markers })
          announce('视角已复位')
        }}
      >
        <Scan />
      </Tool>
      <Tool label="放大" onClick={() => scale(1.22)}>
        <Plus />
      </Tool>
      <span className="lineSep" />
      <Tool label="旋转到背面或正面" onClick={() => face(view.direction === 'back' ? 'front' : 'back')}>
        <RotateCcw />
      </Tool>
      <Tool
        label={ghost ? '结束历史对照' : '历史分身对照'}
        aria-pressed={!!ghost}
        onClick={() => {
          if (ghost) {
            selectGhost(null)
            return
          }
          if (!data.checkpoints.length) {
            open('seal')
            return
          }
          setMode('time')
          setTime('past')
          selectGhost(data.checkpoints[0])
        }}
      >
        <UsersRound />
      </Tool>
      <Tool label="操作指南" onClick={() => open('guide')}>
        <CircleHelp />
      </Tool>
    </div>
  )
}
