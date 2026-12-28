import { AnimatePresence, motion, useReducedMotion } from 'motion/react'
import { useState } from 'react'
import { useNavigate } from 'react-router'
import { Icon } from '@/components/Icon'
import { SubjectPicker } from '@/features/xray/SubjectPicker'
import { nameIn, useSubject, type Subject } from '@/features/xray/useSubject'
import type { Answer } from '@/lib/api/types'
import { count } from '@/lib/format'
import { settle } from '@/lib/motion'
import { AnswerScene, CacheScene, QuestionScene, RerankScene, SearchScene } from './scenes'
import './how.css'

const STEPS: { label: string; title: string; say: (a: Answer) => string; Scene: (p: { answer: Answer; documentName: (id: string) => string }) => React.ReactNode }[] = [
  {
    label: 'Read the question', title: 'The question has to make sense on its own', Scene: QuestionScene,
    say: ({ trace }) =>
      trace.rewritten
        ? 'A follow-up leans on what came before it. The earlier question fills in the missing words, because a search has no memory.'
        : 'This one is complete, so it is searched as typed. A follow-up like “and after that?” would get its missing words from the question before.',
  },
  {
    label: 'Check earlier answers', title: 'Has this been answered before?', Scene: CacheScene,
    say: () => 'If the same question was asked in other words, its answer can be reused at once. Alike is not enough, though. Both must lead to the same lines on the page.',
  },
  {
    label: 'Search', title: 'Two searches go through every passage', Scene: SearchScene,
    say: ({ trace }) =>
      `Documents are cut into passages at their headings. One search looks for the same words, the other for ${trace.engine === 'demo' ? 'similar wording' : 'the same meaning'}. Each catches what the other misses.`,
  },
  {
    label: 'Rerank', title: 'A closer read puts the best first', Scene: RerankScene,
    say: () => 'Search is quick and rough. A second model then reads each finalist next to the full question and scores how well it answers it.',
  },
  {
    label: 'Write the answer', title: 'The answer is tied to its quotes', Scene: AnswerScene,
    say: ({ trace }) =>
      trace.engine === 'demo'
        ? 'The best sentences are quoted word for word. If nothing fits well enough, it says so instead of guessing.'
        : 'The language model sees only the top passages, and must name its source before each sentence. If nothing fits, it says so instead of guessing.',
  },
]

export default function HowView() {
  const subject = useSubject()
  return (
    <div className="view">
      <div className="view__in">
        <h1 className="view__title">How an answer is formed</h1>
        <p className="view__lede">Five steps, shown with the real data of one question.</p>
        {subject && (
          <>
            <SubjectPicker turnId={subject.turnId} question={subject.answer.trace.question} />
            <Player key={subject.answer.id} subject={subject} />
          </>
        )}
      </div>
    </div>
  )
}

function Player({ subject: { answer, documents, turnId } }: { subject: Subject }) {
  const navigate = useNavigate()
  const reduced = useReducedMotion()
  const [{ at, direction }, setStep] = useState({ at: 0, direction: 1 })
  const [playing, setPlaying] = useState(!reduced)
  const go = (next: number) => setStep((s) => ({ at: next, direction: next >= s.at ? 1 : -1 }))
  const choose = (next: number) => {
    setPlaying(false)
    go(next)
  }
  const step = STEPS[at]!
  const isLast = at === STEPS.length - 1

  return (
    <div className="how">
      <ol className="how__steps">
        {STEPS.map((s, i) => (
          <li key={s.label} data-done={i < at || undefined}>
            <button type="button" aria-current={i === at ? 'step' : undefined} onClick={() => choose(i)}>
              {i === at && <motion.span layoutId="step" className="how__lit" transition={settle} />}
              <span className="how__n num">{i + 1}</span>
              <span className="how__label">{s.label}</span>
              {/* The bar is also the clock: when it is full, the next step starts. */}
              {i === at && playing && !reduced && (
                <span key={at} className="how__clock"><i onAnimationEnd={() => (isLast ? setPlaying(false) : go(at + 1))} /></span>
              )}
            </button>
          </li>
        ))}
      </ol>

      <section className="how__stage" aria-live={playing ? 'off' : 'polite'}>
        <AnimatePresence mode="popLayout" initial={false} custom={direction}>
          <motion.div
            key={at} className="how__scene" custom={direction}
            variants={{ from: (d: number) => ({ opacity: 0, x: d * 36 }), here: { opacity: 1, x: 0 }, gone: (d: number) => ({ opacity: 0, x: d * -36, transition: { duration: 0.14 } }) }}
            initial="from" animate="here" exit="gone" transition={{ duration: 0.28, ease: [0.23, 1, 0.32, 1] }}
          >
            <header>
              <h2>{step.title}</h2>
              <p>{step.say(answer)}</p>
            </header>
            <div className="how__picture"><step.Scene answer={answer} documentName={nameIn(documents)} /></div>
          </motion.div>
        </AnimatePresence>
        <footer className="how__controls">
          {!reduced && (
            <button
              type="button" className="button button--small"
              onClick={() => {
                if (!playing && isLast) go(0)
                setPlaying(!playing)
              }}
            >
              <Icon name={playing ? 'pause' : 'play'} size={18} />{playing ? 'Pause' : isLast ? 'Play again' : 'Play'}
            </button>
          )}
          <button type="button" className="icon-button" aria-label="Previous step" disabled={at === 0} onClick={() => choose(at - 1)}><Icon name="back" /></button>
          <button type="button" className="icon-button" aria-label="Next step" disabled={isLast} onClick={() => choose(at + 1)}><Icon name="next" /></button>
          <p className="quiet">{count(answer.trace.llmCalls, 'language model call')} in all</p>
          <button type="button" className="link" onClick={() => void navigate(turnId ? '/x-ray' : '/ask')}>{turnId ? 'See every number' : 'Ask your own question'}</button>
        </footer>
      </section>
    </div>
  )
}
