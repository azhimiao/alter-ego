import type { Metadata, Viewport } from 'next'
import type { ReactNode } from 'react'
import '@fontsource-variable/sora'
import './global.css'
import './panels.css'
import './dialogs.css'
import './responsive.css'
import './phone.css'
import './phoneSheets.css'
import tokens from '@shared/design-tokens.json'

export const metadata: Metadata = {
  title: 'ALTER EGO · 身心数字孪生',
  description: '在三维分身中记录、对照和研究自己的身心变化。',
  icons: { icon: '/mark.svg' },
  robots: { index: false, follow: false },
}
export const viewport: Viewport = {
  width: 'device-width',
  initialScale: 1,
  viewportFit: 'cover',
  themeColor: '#edf5fa',
}

export default function Layout({ children }: { children: ReactNode }) {
  const vars = Object.fromEntries(
    Object.entries(tokens.colors).map(([k, v]) => [
      '--' + k.replace(/[A-Z]/g, (x) => '-' + x.toLowerCase()),
      v,
    ]),
  )
  return (
    <html lang="zh-CN" style={vars as React.CSSProperties}>
      <body>{children}</body>
    </html>
  )
}
