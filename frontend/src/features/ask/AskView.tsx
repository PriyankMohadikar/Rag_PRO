import { useRef } from 'react'
import { useFolio } from '@/app/store'
import { Threads } from '@/features/evidence/Threads'
import { Conversation } from './Conversation'
import { Evidence } from './Evidence'
import './ask.css'

export default function AskView() {
  const desk = useRef<HTMLDivElement>(null)
  const activeTurnId = useFolio((s) => s.activeTurnId)
  const activeCitation = useFolio((s) => s.activeCitation)
  return (
    <div className="ask" ref={desk}>
      <Conversation />
      <section className="ask__evidence" aria-label="Evidence"><Evidence /></section>
      {activeTurnId && <Threads container={desk} source={activeTurnId} active={activeCitation} />}
    </div>
  )
}
