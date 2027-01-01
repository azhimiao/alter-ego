'use client'
import { useDesk } from '@/lib/desk'
import { Loading } from './Common'
import dynamic from 'next/dynamic'
const Helper = dynamic(() => import('./HelperDialogs'), { loading: () => <Loading /> })
const Records = dynamic(() => import('./DataDialogs'), { loading: () => <Loading /> })
const Time = dynamic(() => import('./TimeDialogs'), { loading: () => <Loading /> })
const Study = dynamic(() => import('./ResearchDialogs'), { loading: () => <Loading /> })
const Clinic = dynamic(() => import('./ClinicalDialogs'), { loading: () => <Loading /> })
const PhoneMenus = dynamic(() => import('../mobile/PhoneMenus'), {
  loading: () => <Loading>打开工具</Loading>,
})
const Assistant = dynamic(() => import('../assistant/Assistant'), {
  loading: () => <Loading>正在打开身心助手</Loading>,
})
export default function Dialogs() {
  const { route } = useDesk()
  switch (route?.type) {
    case 'companion':
      return <Assistant />
    case 'quick':
    case 'more':
    case 'explore':
    case 'account':
      return <PhoneMenus />
    case 'storage':
    case 'upload':
    case 'reports':
    case 'photos':
    case 'log':
    case 'confirm':
      return <Records />
    case 'seal':
    case 'past':
    case 'archive':
    case 'follow':
      return <Time />
    case 'study':
    case 'series':
    case 'library':
    case 'protocol':
    case 'sources':
    case 'dispute':
      return <Study />
    case 'visit':
    case 'share':
    case 'brief':
      return <Clinic />
    default:
      return <Helper />
  }
}
