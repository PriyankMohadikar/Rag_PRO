import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { useMemora } from '@/app/store'
import { Icon } from '@/components/Icon'
import { count } from '@/lib/format'

export function Composer() {
  const [text, setText] = useState('')
  const field = useRef<HTMLTextAreaElement>(null)
  const ask = useMemora((s) => s.ask)
  const busy = useMemora((s) => s.turns.at(-1)?.status === 'working')
  const hasTurns = useMemora((s) => s.turns.length > 0)
  const state = useMemora((s) => s.libraryState)
  const readable = useMemora((s) => s.documents.filter((d) => d.status === 'ready').length)
  const canAsk = state === 'ready' && !busy && text.trim().length > 0

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = document.activeElement
      if (e.key !== '/' || e.ctrlKey || e.metaKey || el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement) return
      e.preventDefault()
      field.current?.focus()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const submit = () => {
    if (!canAsk) return
    void ask(text.trim())
    setText('')
  }

  return (
    <form
      className="composer"
      onSubmit={(e) => {
        e.preventDefault()
        submit()
      }}
    >
      <div className="composer__box">
        <label htmlFor="question" className="visually-hidden">Your question</label>
        <div className="composer__grow" data-text={text}>
          <textarea
            id="question" ref={field} rows={1} maxLength={500} enterKeyHint="send" autoComplete="off"
            placeholder={hasTurns ? 'Ask a follow-up' : 'Type a question'}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault()
                submit()
              }
            }}
          />
        </div>
        <button type="submit" className="button" disabled={!canAsk}>Ask<Icon name="send" size={19} /></button>
      </div>
      <p className="composer__note quiet">
        {state === 'loading' ? 'Opening your documents…' : <>Searching {count(readable, 'document')}. <Link to="/documents" className="link">Add your own</Link></>}
      </p>
    </form>
  )
}
