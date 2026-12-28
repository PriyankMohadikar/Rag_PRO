import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useRef } from 'react'
import { useNavigate } from 'react-router'
import { useMemora, type Turn } from '@/app/store'
import type { Citation } from '@/lib/api/types'
import { count, ms, passageName } from '@/lib/format'
import { settle } from '@/lib/motion'
import { AnswerText } from './AnswerText'
import { Composer } from './Composer'
import { StageTrack } from './StageTrack'

/** Below this, a passage only shares a stray word with the question. */
const WORTH_SHOWING = 0.2

const SUGGESTIONS = [
  { question: 'How much notice do I give during probation?', from: 'Employee Handbook' },
  { question: 'Can I book a first-class train ticket?', from: 'Travel and Expenses Policy' },
  { question: 'What does error E7 mean?', from: 'Fathom 3 Field Manual' },
  { question: 'Can I bring my dog to the office?', from: 'Employee Handbook' },
]

export function Conversation() {
  const turns = useMemora((s) => s.turns)
  const ask = useMemora((s) => s.ask)
  const state = useMemora((s) => s.libraryState)
  const loadLibrary = useMemora((s) => s.loadLibrary)
  const hasSamples = useMemora((s) => s.documents.some((d) => d.origin === 'library'))
  const scroller = useRef<HTMLDivElement>(null)
  const seen = useRef(turns.length)
  const count = turns.length

  // A new question goes to the top of the column, with room below for its answer.
  useEffect(() => {
    if (!count) return
    const last = scroller.current?.querySelector<HTMLElement>('.turn:last-of-type')
    // Coming back from another section is not a new question, so don't scroll through the whole conversation.
    if (last && scroller.current) scroller.current.scrollTo({ top: count > 1 ? last.offsetTop - 8 : 0, behavior: seen.current === count ? 'instant' : 'smooth' })
    seen.current = count
  }, [count])

  return (
    <section className="talk" aria-label="Conversation">
      <div className="talk__scroll" ref={scroller} data-scroller>
        {count === 0 ? (
          <div className="opening">
            <h1>Ask, and see the page it came from.</h1>
            {state === 'waking' && <p role="status">The server is waking up. That takes about a minute, and only for the first visitor in a while.</p>}
            {state === 'failed' && (
              <div className="turn__failed" role="alert">
                <p>Your documents didn’t load. The server isn’t answering right now.</p>
                <button type="button" className="button button--small" onClick={() => void loadLibrary()}>Try again</button>
              </div>
            )}
            {hasSamples && (
              <>
                <p>Three made-up documents are ready to try. You can add your own at any time.</p>
                <ul className="opening__list">
                  {SUGGESTIONS.map((s, i) => (
                    <motion.li key={s.question} initial={{ opacity: 0, y: 12 - i * 2 }} animate={{ opacity: 1, y: 0 }} transition={{ ...settle, delay: [0, 0.06, 0.11, 0.15][i] }}>
                      <button type="button" onClick={() => void ask(s.question)}>
                        <span>{s.question}</span>
                        <small className="quiet">{s.from}</small>
                      </button>
                    </motion.li>
                  ))}
                </ul>
              </>
            )}
          </div>
        ) : (
          turns.map((t) => <TurnView key={t.id} turn={t} />)
        )}
      </div>
      <Composer />
    </section>
  )
}

/** Phones have no room for the page beside the answer, so it opens on top. */
const isNarrow = () => matchMedia('(max-width: 900px)').matches

function TurnView({ turn }: { turn: Turn }) {
  const navigate = useNavigate()
  const active = useMemora((s) => s.activeTurnId === turn.id)
  const activeCitation = useMemora((s) => s.activeCitation)
  const documents = useMemora((s) => s.documents)
  const showCitation = useMemora((s) => s.showCitation)
  const selectTurn = useMemora((s) => s.selectTurn)
  const openPage = useMemora((s) => s.openPage)
  const openReader = useMemora((s) => s.openReader)
  const ask = useMemora((s) => s.ask)
  const trace = turn.answer?.trace
  const reused = trace?.cache.outcome === 'exact' || trace?.cache.outcome === 'similar'
  const closest = turn.answer?.kind === 'not-found' ? turn.answer.trace.candidates.filter((c) => c.rerankScore >= WORTH_SHOWING).slice(0, 2) : []
  const nameOf = (id: string) => documents.find((d) => d.id === id)?.name ?? 'Removed document'
  const pick = (c: Citation) => {
    showCitation(turn.id, c)
    if (isNarrow()) openReader({ documentId: c.documentId, page: c.page })
  }
  const go = (path: string) => {
    selectTurn(turn.id)
    void navigate(path)
  }

  return (
    <motion.article className="turn" data-active={active || undefined} initial={turn.status === 'working' ? { opacity: 0, y: 14 } : false} animate={{ opacity: 1, y: 0 }} transition={settle}>
      <h2>{turn.question}</h2>
      {trace?.rewritten && <p className="turn__reading quiet">Searched as: {trace.standaloneQuestion}</p>}

      <AnimatePresence initial={false} mode="popLayout">
        {turn.status === 'working' && !turn.segments.length && (
          <motion.div key="track" exit={{ opacity: 0, transition: { duration: 0.12 } }}><StageTrack stage={turn.stage} /></motion.div>
        )}
      </AnimatePresence>
      <div aria-live="polite">
        {turn.segments.length > 0 && (
          <AnswerText
            source={turn.id} segments={turn.segments} active={active ? activeCitation : null}
            onPick={pick} describe={(c) => `${nameOf(c.documentId)}, page ${c.page}`}
          />
        )}
      </div>

      {closest.length > 0 && (
        <div className="turn__closest">
          <p className="quiet">The closest sections, in case they help:</p>
          <ul>
            {closest.map((c) => (
              <li key={c.passage.id}>
                <button
                  type="button" className="link"
                  onClick={() => (isNarrow() ? openReader : (p: { documentId: string; page: number }) => openPage(p.documentId, p.page))({ documentId: c.passage.documentId, page: c.passage.page })}
                >
                  {passageName(c.passage)}
                </button>{' '}
                <span className="quiet">{nameOf(c.passage.documentId)}, page {c.passage.page}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {turn.status === 'failed' && (
        <div className="turn__failed" role="alert">
          <p>{turn.error}</p>
          <button type="button" className="button button--small" onClick={() => void ask(turn.question)}>Ask again</button>
        </div>
      )}

      {trace && turn.answer?.kind !== 'clarify' && (
        <motion.footer className="turn__foot" initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
          <button type="button" className="button button--soft button--small" onClick={() => go('/how-it-works')}>How it was formed</button>
          <button type="button" className="button button--soft button--small" onClick={() => go('/x-ray')}>X-ray</button>
          <p className="quiet">
            {reused ? (trace.cache.outcome === 'exact' ? 'Reused an earlier answer.' : 'Reused the answer to a similar question.') : `${ms(trace.stages.reduce((sum, s) => sum + s.ms, 0))}, ${count(trace.passagesSearched, 'passage')} searched`}{' '}
            {reused && <button type="button" className="link" onClick={() => void ask(trace.standaloneQuestion, { skipCache: true })}>Answer it fresh</button>}
          </p>
        </motion.footer>
      )}
    </motion.article>
  )
}
