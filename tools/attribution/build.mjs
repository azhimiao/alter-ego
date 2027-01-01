/**
 * Rebuild the web third-party notices from the exact Windows npm install.
 * No network requests, module loading from node_modules, or lifecycle scripts.
 */
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { existsSync, lstatSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { parseArgs } from 'node:util'

const project = fileURLToPath(new URL('../../', import.meta.url))
const { values } = parseArgs({
  options: {
    install: { type: 'string', default: project },
    check: { type: 'boolean' },
    out: { type: 'string' },
  },
})
const install = resolve(values.install)
const read = (file) => readFileSync(file, 'utf8').replace(/^\uFEFF/, '').replace(/\r\n?/g, '\n')
const bytesHash = (value) => createHash('sha256').update(value).digest('hex')
const fileHash = (file) => bytesHash(readFileSync(file))
const by = (a, b) => a < b ? -1 : a > b ? 1 : 0

// Normalise line endings so git autocrlf does not change the generated files.
const lockText = read(join(project, 'package-lock.json'))
assert.equal(bytesHash(read(join(install, 'package-lock.json'))), bytesHash(lockText), '锁文件不同')
const lock = JSON.parse(lockText)
assert.equal(lock.lockfileVersion, 3)
const web = JSON.parse(read(join(project, 'apps/web/package.json')))
for (const field of ['dependencies', 'devDependencies']) {
  assert.deepEqual(lock.packages['apps/web'][field], web[field], `请更新 ${field} 的锁文件`)
}
const node = (file) => join(install, 'node_modules', file)
const moduleText = (file) => read(node(file))

function* files(folder, prefix = '') {
  for (const name of readdirSync(folder).sort()) {
    if (name === 'node_modules') continue // Nested packages have their own lock entries.
    const file = join(folder, name)
    const info = lstatSync(file)
    if (info.isDirectory()) yield* files(file, prefix + name + '/')
    else if (info.isFile()) yield prefix + name
  }
}

const isLicense = /^licen[sc]e(?:[.-](?:mit|md|txt|rst))?$/i
const isOtherNotice = /^(?:authors|copying|copyright(?:notice)?|disclaimer|(?:.*\.)?legal|notice|patents|thirdparty(?:notice(?:s|text)?)?)(?:[.-](?:md|txt|rst))?$/i
const docs = new Map()
function register(origin, content) {
  const text = content.replace(/\n+$/, '') + '\n'
  assert(text.trim().length > 0 && !/[\0\uFFFD]/.test(text), `请核对文本编码 ${origin}`)
  if (!docs.has(text)) {
    docs.set(text, {
      id: 'L' + String(docs.size + 1).padStart(3, '0'),
      sources: new Set(),
    })
  }
  docs.get(text).sources.add(origin)
  return docs.get(text).id
}

// Reuse the local standard MIT permission and disclaimer text verbatim. For
// upstream packages that omit LICENSE, keep attribution and provenance separate.
const mit = moduleText('meshoptimizer/LICENSE.md')
const mitBody = mit.slice(mit.indexOf('Permission is hereby granted'))
assert(mitBody.startsWith('Permission') && mitBody.includes('WARRANTY'))
const mitText = (credit) => 'MIT License\n\n' + credit + '\n\n' + mitBody
const nextLicense = moduleText('next/license.md')
const reactLicense = moduleText('react/LICENSE')
const reactRFC = 'https://github.com/reactjs/rfcs/blob/main/text/0227-server-module-conventions.md'
const nextSource = 'https://github.com/vercel/next.js/blob/v15.5.31'
const fiberSource = 'https://github.com/pmndrs/react-three-fiber/blob/v9.8.2/LICENSE'
const dlvSource = 'https://github.com/developit/dlv/blob/1.1.3/README.md#license'
const supplement = new Map([
  ['@next/env@15.5.31', [nextSource + '/license.md', nextLicense]],
  ['@next/swc-win32-x64-msvc@15.5.31', [nextSource + '/license.md', nextLicense]],
  ['@react-three/fiber@9.8.2', [fiberSource, mitText('Copyright (c) 2019-2025 Poimandres')]],
  ['client-only@0.0.1', [reactRFC + ' + react/LICENSE', reactLicense]],
  ['dlv@1.1.3', [dlvSource, mitText('Author (package.json): Jason Miller (developit)')]],
])

const packages = []
const omitted = []
let linked = 0
let supplemented = 0
for (const [path, meta] of Object.entries(lock.packages).sort(([a], [b]) => by(a, b))) {
  if (!path.includes('node_modules/')) continue
  if (meta.link) {
    assert.equal(meta.resolved, 'apps/web')
    continue
  }
  assert(!path.includes('\\') && !path.includes('..') && path.startsWith('node_modules/'),
    `请检查安装路径 ${path}`)
  const name = path.split('node_modules/').at(-1)
  const key = name + '@' + meta.version
  const folder = join(install, path)
  if (!existsSync(folder)) {
    assert(meta.optional, `缺少 ${key}`)
    omitted.push(key)
    continue
  }
  assert(lstatSync(folder).isDirectory(), `不是普通目录 ${key}`)
  const pkg = JSON.parse(read(join(folder, 'package.json')))
  assert.equal(pkg.name, name)
  assert.equal(pkg.version, meta.version)
  assert.equal(typeof pkg.license, 'string', `缺少许可声明 ${key}`)
  assert.match(pkg.license, /^[a-zA-Z0-9.() -]+$/)
  const refs = new Set()
  let rootText = false
  for (const rel of files(folder)) {
    const leaf = rel.split('/').at(-1)
    if (!isLicense.test(leaf) && !isOtherNotice.test(leaf)) continue
    const text = read(join(folder, rel))
    // esbuild emits empty sidecars when a chunk has no extracted notices.
    if (/\.LEGAL\.txt$/i.test(leaf) && text.length === 0) continue
    const id = register(`${key}/${rel}`, text)
    if (rel.includes('/')) linked++
    else {
      refs.add(id)
      if (isLicense.test(leaf)) rootText = true
    }
  }
  if (name.startsWith('@img/sharp-')) {
    // The Apache text alone omits libvips and the other prebuilt components.
    const readme = read(join(folder, 'README.md'))
    assert(readme.includes('## Licensing'))
    refs.add(register(`${key}/README.md#licensing`, readme.slice(readme.indexOf('## Licensing'))))
  }
  if (!rootText) {
    assert(pkg.license === 'MIT' && supplement.has(key), `请补充 ${key} 的许可证正文`)
    const [origin, content] = supplement.get(key)
    refs.add(register(`${key} · ${origin}`, content))
    supplemented++
  }
  assert(refs.size > 0)
  let group = '其他间接依赖'
  if (Object.hasOwn(web.dependencies, name)) group = '前端直接依赖'
  else if (Object.hasOwn(web.devDependencies, name)) group = '开发直接依赖'
  else if (meta.dev) group = '开发间接依赖'
  else if (meta.optional) group = '可选依赖'
  packages.push({ name, key, version: pkg.version, license: pkg.license, group,
    path: path.slice('node_modules/'.length), refs: [...refs].join('、') })
}

assert.equal(packages.filter((pkg) => pkg.group === '前端直接依赖').length,
  Object.keys(web.dependencies).length, '前端依赖覆盖遗漏')
assert(packages.some(({ name }) => name === '@next/swc-win32-x64-msvc'),
  '当前文档基于 Windows x64 完整安装，请检查可选依赖')
const ids = (name) => {
  const item = packages.find((pkg) => pkg.name === name)
  assert(item, `请核对 ${name}`)
  return item.refs
}

// A few shipped components are embedded inside other packages, so npm's lock
// alone cannot identify them. Pin these observations to the inspected sources.
const decoderPath = 'three/examples/jsm/libs/meshopt_decoder.module.js'
assert.match(moduleText(decoderPath), /Built from meshoptimizer 0\.22\b/)
register(decoderPath, mit)
const reconciler = '@react-three/fiber/react-reconciler/index.js'
assert(moduleText(reconciler).includes('Copyright (c) Meta Platforms, Inc. and affiliates.'))
register(reconciler, reactLicense)
register('@react-three/fiber/react-reconciler/constants.js', reactLicense)
const room = 'three/examples/jsm/environments/RoomEnvironment.js'
assert(moduleText(room).includes('google/model-viewer'))
const roomSource = 'https://github.com/google/model-viewer/blob/master/packages/model-viewer/src/three-components/EnvironmentScene.ts'
const roomID = register(room + ' · EnvironmentScene · Copyright 2021 Google LLC. All Rights Reserved. · ' + roomSource,
  moduleText('@dimforge/rapier3d-compat/LICENSE'))
const legacy = 'next/dist/build/polyfills/polyfill-nomodule.js'
assert(moduleText(legacy).includes('3.38.1') && moduleText(legacy).includes('2014-2024 Denis Pushkarev'))
const coreURL = 'https://github.com/zloirock/core-js/blob/v3.38.1/LICENSE'
const fetchURL = 'https://github.com/github/fetch/blob/v3.0.0/LICENSE'
const coreID = register(legacy + ' · core-js 3.38.1 · ' + coreURL,
  mitText('Copyright (c) 2014-2024 Denis Pushkarev'))
const fetchID = register(legacy + ' · whatwg-fetch 3.0.0 · ' + fetchURL,
  mitText('Copyright (c) 2014-2016 GitHub, Inc.'))
assert(packages.some(({ key }) => key === 'object-assign@4.1.1'))
register(legacy + ' · object-assign 4.1.1', moduleText('object-assign/license'))
const font = '@fontsource-variable/sora'
const fontMeta = JSON.parse(moduleText(`${font}/metadata.json`))
const fontCSS = moduleText(`${font}/index.css`)
assert(moduleText(`${font}/LICENSE`).includes(fontMeta.license.attribution))
const weights = [...fontCSS.matchAll(/url\(\.\/files\/([\w.-]+\.woff2)\)/g)]
  .map(([, file]) => [file, fileHash(node(`${font}/files/${file}`))])
assert.equal(weights.length, 2)
if (values.out) {
  const out = resolve(values.out)
  const exported = [...files(out)]
  const actual = exported.filter((name) => /\.(?:woff2?|otf|ttf)$/i.test(name))
    .map((name) => fileHash(join(out, name))).sort()
  assert.deepEqual(actual, weights.map(([, hash]) => hash).sort(), '导出字体与 Sora 文件不同')
  assert(!exported.some((name) => /(?:^|\/)(?:sharp[-.]|libvips)|\.(?:node|dll)$/i.test(name)),
    '导出目录含构建工具，请另行复核')
  console.log('Checked static export font bytes and native file names.')
}

const rules = '='.repeat(76)
const body = [
  'ALTER EGO  |  Web third-party notices',
  '',
  '按编号或包名搜索。索引、补充材料来源及范围说明见同目录的《前端依赖许可.md》。',
  'Identical texts are grouped. References may include build-only dependencies.',
  '',
  ...[...docs].flatMap(([text, { id, sources }]) => [
    rules, '[' + id + ']', ...[...sources].sort().map((s) => '  ' + s), '', text,
  ]),
].join('\n')

const packageTable = (group) => [
  `## ${group}`,
  '',
  '| 软件包 | 锁定版本 | 包声明 | 文本编号 |',
  '| --- | --- | --- | --- |',
  ...packages.filter((item) => item.group === group).map(({ name, version, path, license, refs }) =>
    `| [${name}](https://www.npmjs.com/package/${name}/v/${version})` +
    (path === name ? '' : `（嵌套于 ${path.split('/node_modules/')[0]}）`) +
    ` | ${version} | ${license} | ${refs} |`),
  '',
].join('\n')

const md = [
  '# 前端依赖许可与署名',
  '',
  `[许可和版权声明全文](前端依赖许可.txt)可离线检索。按包名或下表编号定位，网址供人工核对。`,
  '',
  `Windows x64 构建环境装有 ${packages.length} 个第三方 npm 包实例，涉及 ${new Set(packages.map((p) => p.key)).size} 个不同的包名与版本组合。另有 ${omitted.length} 个锁定的可选包未安装。本表根据 [锁文件](../package-lock.json) 和实际安装目录生成，包括开发工具。应用交付静态页面和源码，不随附 npm 安装目录。`,
  '',
  '## 页面使用的字体和图标',
  '',
  `- **Sora Variable · ${fontMeta.version}**　[${fontMeta.license.attribution.split(' (')[0]}](https://github.com/sora-xor/sora-font)。Fontsource 提供 Latin 和 Latin Extended 两个 WOFF2 文件，字重为 100–800。沿用 [SIL Open Font License 1.1](https://github.com/google/fonts/blob/main/ofl/sora/OFL.txt)（${ids(font)}）。中文字体由设备提供。`,
  `- **Lucide**　Lucide Contributors 2025，ISC。Feather 衍生部分由 Cole Bemis 2013–2023 持有版权，采用 MIT。两段声明同见 ${ids('lucide-react')}。`,
  '',
  '| Fontsource 源文件 | SHA-256 |',
  '| --- | --- |',
  ...weights.map(([file, hash]) => `| ${file} | ${hash} |`),
  '',
  '## 三维组件与嵌入代码',
  '',
  `- **Three.js** 提供 glTF 读取和场景环境（${ids('three')}）。其 MeshoptDecoder 来自 meshoptimizer 0.22，Arseny Kapoulkine，MIT（${ids('meshoptimizer')}）。RoomEnvironment 源注释指向 Google 的 [EnvironmentScene](${roomSource})。附上该参考实现的声明与 Apache 2.0 正文（${roomID}）。`,
  `- **React Three Fiber** 采用 [Poimandres 的 MIT 许可](${fiberSource})（${ids('@react-three/fiber')}），其中嵌入的 react-reconciler 标有 Meta Platforms, Inc. and affiliates 的 MIT 声明（${ids('react')}）。`,
  `- **Next.js** 的[旧版浏览器兼容包](${nextSource}/packages/next-polyfill-nomodule/package.json)中还含 [core-js 3.38.1](${coreURL})（${coreID}）、[whatwg-fetch 3.0.0](${fetchURL})（${fetchID}）和 object-assign 4.1.1（${ids('object-assign')}）。`,
  '',
  '## 构建和核查范围',
  '',
  `- caniuse-lite 是 [Can I use](https://caniuse.com/ciu/about) 兼容性数据的精简版。原始数据由 Alexis Deveria 及社区贡献，精简版由 Ben Briggs 等维护，按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 提供（${ids('caniuse-lite')}）。本项目将其用于构建。`,
  '- sharp 及其可选二进制组件属于 Node.js 构建环境。清单保留这些包的许可文件和预编译库清单，含 libvips 的 LGPL 条款说明。安装目录中的示例资源也可能附带声明，例如 Three.js 的示例字体。仅有声明不代表这些文件被打入前端。',
  `- 文本附件另含 ${linked} 份包内子目录声明，按相对路径检索，例如 next 的 dist/compiled 目录。相同正文共用编号。许可缩写来自安装包的 package.json，具体范围和版权见附带文本。`,
  `- ${supplemented} 个安装包声明 MIT 但没有在包根目录放置许可正文。@next/env 与 @next/swc-win32-x64-msvc 采用同版本 [Next.js 项目许可](${nextSource}/license.md)，@react-three/fiber 对照上游同版本许可。client-only 的项目链接指向 React，附 [React 项目许可](https://github.com/facebook/react/blob/main/LICENSE)和[标记包说明](${reactRFC})。[dlv](${dlvSource}) 取包中作者署名及标准 MIT 文本。补充的标准 MIT 正文取自本地同文许可。`,
  '- 本清单限前端 npm 依赖。人体模型、后端环境、语言模型和语音模型见各自的随附说明。',
  '',
  ...['前端直接依赖', '开发直接依赖', '其他间接依赖', '开发间接依赖', '可选依赖'].map(packageTable),
  '## 仅锁定、未安装的可选包',
  '',
  '以下条目未进入本次 Windows x64 安装目录，不收录其许可正文。',
  '',
  ...omitted.map((key) => '- ' + key),
  '',
  '## 复现',
  '',
  '参见[重建与核查](../tools/attribution/README.md)。',
  '',
  `- 锁文件 SHA-256（统一为 UTF-8 和 LF）为 ${bytesHash(lockText)}。`,
  `- 前端依赖许可.txt 的 SHA-256（UTF-8、LF）为 ${bytesHash(body)}。`,
  '',
].join('\n')

for (const [ext, text] of [['md', md], ['txt', body]]) {
  const name = `前端依赖许可.${ext}`
  const dest = join(project, 'docs', name)
  assert(!text.includes(install) && !text.includes(project), '输出含本地路径')
  if (values.check) assert.equal(bytesHash(read(dest)), bytesHash(text), `${name} 与本地安装不一致`)
  else writeFileSync(dest, text, 'utf8')
  console.log(values.check ? 'Verified' : 'Wrote', name, bytesHash(text))
}
console.log(packages.length, 'installed,', omitted.length, 'optional absent,', docs.size, 'distinct notices.')
