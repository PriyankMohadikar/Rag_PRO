import { animate, motion, useReducedMotion, useScroll, useTransform } from 'motion/react'
import { useCallback, useRef, useState } from 'react'
import { Link } from 'react-router'
import { AnswerText } from '@/features/ask/AnswerText'
import { PageView } from '@/features/evidence/PageView'
import { Threads } from '@/features/evidence/Threads'
import { demo, HERO_QUESTIONS, type Examples } from '@/lib/example'
import { easeOut, settle } from '@/lib/motion'

const LINES = ['Answers with the page', 'still attached.']

interface Props {
  shown: Examples | null
  failed: boolean
  nameOf: (id: string) => string
}

export function Hero({ shown, failed, nameOf }: Props) {
  const [picked, setPicked] = useState(0)
  const root = useRef<HTMLElement>(null)
  const sheet = useRef<HTMLDivElement>(null)
  const still = useReducedMotion()
  const { scrollYProgress } = useScroll({ target: root, offset: ['start start', 'end start'] })
  const dim = useTransform(scrollYProgress, [0, 1], [0, 0.55])
  const answer = shown?.hero[picked]
  const citation = answer?.citations[0]

  /** Turns the sheet to the quoted lines. Its scrolling keeps the thread tied on the way. */
  const bringQuoteIntoView = useCallback(() => {
    const view = sheet.current
    const passage = view?.querySelector<HTMLElement>('[data-passage]')
    if (!view || !passage) return
    const offset = passage.getBoundingClientRect().top - view.getBoundingClientRect().top
    const to = Math.max(0, Math.min(view.scrollHeight - view.clientHeight, view.scrollTop + offset - view.clientHeight * 0.52))
    if (still) view.scrollTop = to
    else animate(view.scrollTop, to, { duration: 0.9, ease: easeOut, onUpdate: (v) => (view.scrollTop = v) })
  }, [still])

  return (
    <section className="hero" ref={root}>
      <h1 aria-label={LINES.join(' ')}>
        {LINES.map((line, l) => (
          <span key={line} className="hero__line" aria-hidden="true">
            {line.split(' ').map((word, w) => (
              <span key={w} className="hero__mask">
                <motion.span initial={still ? false : { y: '108%' }} animate={{ y: 0 }} transition={{ duration: 0.95, ease: easeOut, delay: 0.05 + (l * 4 + w) * 0.06 }}>
                  {word}
                </motion.span>
              </span>
            ))}
          </span>
        ))}
      </h1>

      <div className="hero__say">
        <p className="hero__lede">Ask your documents a question. Memora replies in a sentence or two and lights up the exact lines it came from.</p>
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
                  source={`hero-${picked}`} active={citation.n} onPick={bringQuoteIntoView}
                  segments={answer.segments.slice(0, 1).map((s) => ({ text: s.text, citation }))}
                  describe={(c) => `${nameOf(c.documentId)}, page ${c.page}`}
                />
              </motion.div>
            )}
          </div>
        </div>
      </div>

      <div className="hero__page" ref={sheet} data-scroller>
        {citation && (
          <motion.div initial={{ opacity: 0, y: still ? 0 : 80 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.9, ease: easeOut }}>
            <PageView
              client={demo} documentId={citation.documentId} page={citation.page} marks={[{ n: citation.n, quote: citation.quote }]}
              activeMark={citation.n} label={`${nameOf(citation.documentId)}, page ${citation.page}`} onPlaced={bringQuoteIntoView}
            />
          </motion.div>
        )}
      </div>
      <Threads container={root} source={`hero-${picked}`} active={citation?.n ?? null} />
      <motion.div className="hero__dim" aria-hidden="true" style={{ opacity: dim }} />
    </section>
  )
}
