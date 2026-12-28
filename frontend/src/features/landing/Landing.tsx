import { motion } from 'motion/react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { ThemeToggle } from '@/components/ThemeToggle'
import { Wordmark } from '@/components/Wordmark'
import { AnswerText } from '@/features/ask/AnswerText'
import { PageView } from '@/features/evidence/PageView'
import { Threads } from '@/features/evidence/Threads'
import { RankChart } from '@/features/xray/RankChart'
import { SimilarityBar } from '@/features/xray/SimilarityBar'
import { client } from '@/lib/api/client'
import type { Answer } from '@/lib/api/types'
import { demo, HERO_QUESTIONS, loadExamples, RERANK_QUESTION, type Examples } from '@/lib/example'
import { easeOut, settle } from '@/lib/motion'
import './landing.css'

export default function Landing() {
  const [shown, setShown] = useState<Examples | null>(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    document.title = 'Folio: answers with the page they came from'
    loadExamples().then(setShown, () => setFailed(true))
  }, [])
  const nameOf = (id: string) => shown?.documents.find((d) => d.id === id)?.name ?? ''

  return (
    <div className="landing">
      <header className="landing__top">
        <Wordmark />
        <nav aria-label="Main">
          <Link to="/how-it-works">How it works</Link>
          <ThemeToggle className="landing__theme" />
        </nav>
      </header>
      <main>
        <Hero shown={shown} failed={failed} nameOf={nameOf} />

        <div className="landing__sheet">
          <section className="explain">
            <div>
              <h2>Search finds it. A second look puts it first.</h2>
              <p>
                Someone asks “{RERANK_QUESTION}” Keyword search likes the hotel section best. Reading each passage against the whole question moves the approval rule to the top.
              </p>
              <p>Each line is a passage. The coloured ones were quoted.</p>
            </div>
            <div className="explain__figure">
              {shown && <RankChart candidates={shown.rerank.trace.candidates.slice(0, 5)} similarityLabel="Wording" documentName={nameOf} />}
            </div>
          </section>

          <section className="explain explain--flip">
            <div>
              <h2>Similar questions can need different answers.</h2>
              <p>
                Folio reuses an answer when a question comes back in other words, which saves a call to the language model. But “during probation” and “after probation” look almost the same and mean seven days or two months.
              </p>
              <p>So similar wording is only the first test. Both questions must also lead to the same lines on the page.</p>
            </div>
            <ol className="lookalikes">
              {shown?.lookalikes.map((a, i) => (
                <li key={i}>
                  <h3>{a.trace.question}</h3>
                  <SimilarityBar cache={a.trace.cache} />
                  <p className="quiet">{verdict(a)}</p>
                </li>
              ))}
            </ol>
          </section>

          <section className="closing">
            <h2>Now try it on your own documents.</h2>
            <p>
              {client.engine === 'demo'
                ? 'This demo runs entirely in your browser, so a file you add never leaves the tab. It quotes your documents word for word.'
                : 'The examples on this page run in your browser on sample documents. Inside, a language model writes the answers, and every one still points to the exact lines it came from.'}
            </p>
            <div>
              <Link to="/ask" className="button">Ask a question</Link>
              <Link to="/documents" className="button button--soft">Add documents</Link>
            </div>
          </section>
        </div>
      </main>
    </div>
  )
}

function verdict(a: Answer): string {
  if (a.trace.cache.outcome === 'similar') return 'Same evidence. The earlier answer is reused.'
  if (a.trace.cache.outcome === 'rejected') return 'Different evidence. Answered from scratch.'
  return 'Asked first, so it is answered and remembered.'
}

function Hero({ shown, failed, nameOf }: { shown: Examples | null; failed: boolean; nameOf: (id: string) => string }) {
  const [picked, setPicked] = useState(0)
  const root = useRef<HTMLElement>(null)
  const answer = shown?.hero[picked]
  const citation = answer?.citations[0]
  const noop = useCallback(() => {}, [])

  return (
    <section className="hero" ref={root}>
      <div className="hero__say">
        <h1>Answers with the page still attached.</h1>
        <p className="hero__lede">Ask your documents a question. Folio replies in a sentence or two and lights up the exact lines it came from.</p>
        <Link to="/ask" className="button hero__go">Ask a question</Link>
        <div className="hero__try">
          <div className="hero__questions" role="group" aria-label="Example questions">
            {HERO_QUESTIONS.map((q, i) => (
              <button key={q} type="button" aria-pressed={i === picked} onClick={() => setPicked(i)}>
                {i === picked && <motion.span layoutId="hero-question" className="hero__lit" transition={settle} />}
                <span>{q}</span>
              </button>
            ))}
          </div>
          <div className="hero__answer" aria-live="polite">
            {failed && <p role="alert">The sample documents didn’t load. Reload the page to try again.</p>}
            {answer && citation && (
              <motion.div key={picked} initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
                <AnswerText
                  source={`hero-${picked}`} active={citation.n} onPick={noop}
                  segments={answer.segments.slice(0, 1).map((s) => ({ text: s.text, citation }))}
                  describe={(c) => `${nameOf(c.documentId)}, page ${c.page}`}
                />
              </motion.div>
            )}
          </div>
        </div>
      </div>
      {citation && (
        <motion.div className="hero__page" initial={{ opacity: 0, y: 60 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.8, ease: easeOut }}>
          <PageView
            client={demo} documentId={citation.documentId} page={citation.page} marks={[{ n: citation.n, quote: citation.quote }]}
            activeMark={citation.n} label={`${nameOf(citation.documentId)}, page ${citation.page}`}
          />
        </motion.div>
      )}
      <Threads container={root} source={`hero-${picked}`} active={citation?.n ?? null} />
    </section>
  )
}
