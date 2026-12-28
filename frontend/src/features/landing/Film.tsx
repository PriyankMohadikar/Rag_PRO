import { AnimatePresence, motion, useMotionValue, useMotionValueEvent, useReducedMotion, useScroll, useSpring, useTransform, type MotionValue } from 'motion/react'
import { useCallback, useEffect, useMemo, useRef, useState, type RefObject } from 'react'
import { AnswerText } from '@/features/ask/AnswerText'
import { PageView } from '@/features/evidence/PageView'
import { Threads } from '@/features/evidence/Threads'
import type { Answer, Candidate, Passage } from '@/lib/api/types'
import { demo, type Examples } from '@/lib/example'
import { count as counted, passageName } from '@/lib/format'
import { locate, type Box } from '@/lib/pdf/locate'
import './film.css'

/** Where in the scroll, from 0 to 1, each thing happens. Every step has a fifth of it. */
const T = {
  scan: [0.02, 0.15],
  lift: [0.2, 0.32],
  ask: [0.4, 0.44],
  words: [0.45, 0.48],
  similar: [0.51, 0.54],
  line: [0.6, 0.67],
  sort: [0.71, 0.78],
  tie: [0.81, 0.88],
} as const
const STEPS = 5
const PAGE_RATIO = 297 / 210
const easing = (v: number) => (v < 0.5 ? 4 * v ** 3 : 1 - (-2 * v + 2) ** 3 / 2)

interface Props {
  shown: Examples | null
  nameOf: (id: string) => string
}

/**
 * One question, from the page to the answer, moved by the scroll.
 * The passages, ranks and scores are what the engine really returned for it.
 */
export function Film({ shown, nameOf }: Props) {
  const root = useRef<HTMLElement>(null)
  const still = Boolean(useReducedMotion())
  const [step, setStep] = useState(0)
  const { scrollYProgress } = useScroll({ target: root, offset: ['start start', 'end end'] })
  const smooth = useSpring(scrollYProgress, { stiffness: 140, damping: 32, restDelta: 0.0005 })
  const chosen = useMotionValue(0.19)
  // With reduced motion nothing is tied to the scroll. The numbers turn the scenes instead.
  const progress = still ? chosen : smooth
  useMotionValueEvent(progress, 'change', (v) => setStep(Math.max(0, Math.min(STEPS - 1, Math.floor(v * STEPS)))))

  const go = (i: number) => {
    const at = (i + 0.95) / STEPS
    if (still) return chosen.set(at)
    const el = root.current!
    window.scrollTo({ top: window.scrollY + el.getBoundingClientRect().top + at * (el.offsetHeight - window.innerHeight), behavior: 'smooth' })
  }

  const steps = useMemo(() => (shown ? describe(shown) : []), [shown])
  return (
    <section className="film" ref={root} data-still={still || undefined} aria-label="How a question finds its answer">
      <div className="film__pin">
        <div className="film__say">
          <ol>
            {steps.map((s, i) => (
              <li key={i} data-on={i === step || undefined}>
                <h2>{s.title}</h2>
                <p>{s.text}</p>
              </li>
            ))}
          </ol>
          <div className="film__steps" role="group" aria-label="Go to a step">
            {steps.map((s, i) => (
              <button key={i} type="button" aria-label={`Step ${i + 1}: ${s.title}`} aria-current={i === step ? 'step' : undefined} onClick={() => go(i)}>
                <Fill progress={progress} index={i} />
              </button>
            ))}
          </div>
        </div>
        {shown && <Stage shown={shown} nameOf={nameOf} progress={progress} step={step} />}
      </div>
    </section>
  )
}

function Fill({ progress, index }: { progress: MotionValue<number>; index: number }) {
  const scaleX = useTransform(progress, [index / STEPS, (index + 1) / STEPS], [0, 1])
  return <motion.i style={{ scaleX }} />
}

function describe({ rerank, documents, passages }: Examples) {
  const { candidates, passagesSearched } = rerank.trace
  const first = [...candidates].sort((a, b) => a.rerankRank - b.rerankRank)[0]
  const moved = first && first.fusedRank > 1
  return [
    { title: 'It reads every page.', text: 'Each section becomes a passage that keeps its heading and its page number.' },
    { title: 'All passages share one pool.', text: `${counted(documents.length, 'document')} become ${counted(passages.length, 'passage')}, ready to be searched together.` },
    { title: 'A question lights up the likely ones.', text: `One search looks for the same words, another for similar wording. ${candidates.length} of ${passagesSearched} go on.` },
    {
      title: 'A second look puts the best first.',
      text: first ? `Each one is read against the whole question. “${passageName(first.passage)}” ${moved ? `climbs from number ${first.fusedRank} to the top` : 'stays on top'}.` : '',
    },
    { title: 'The answer stays tied to its page.', text: 'It is built from the best passages, and every line leads back to where it was written.' },
  ]
}

interface StageProps {
  shown: Examples
  nameOf: (id: string) => string
  progress: MotionValue<number>
  step: number
}

function Stage({ shown, nameOf, progress, step }: StageProps) {
  const stage = useRef<HTMLDivElement>(null)
  const [size, setSize] = useState({ w: 0, h: 0 })
  useEffect(() => {
    const observer = new ResizeObserver(([e]) => setSize({ w: Math.floor(e!.contentRect.width), h: Math.floor(e!.contentRect.height) }))
    observer.observe(stage.current!)
    return () => observer.disconnect()
  }, [])
  return (
    // A picture of what the steps say in words, so it is hidden from screen readers and the Tab key.
    <div className="film__stage" ref={stage} inert>
      {size.w > 0 && size.h > 0 && <Scene {...size} root={stage} answer={shown.rerank} passages={shown.passages} nameOf={nameOf} progress={progress} step={step} />}
    </div>
  )
}

interface SceneProps extends Omit<StageProps, 'shown'> {
  w: number
  h: number
  root: RefObject<HTMLDivElement | null>
  answer: Answer
  passages: Passage[]
}

function Scene({ w, h, root, answer, passages, nameOf, progress, step }: SceneProps) {
  const cited = answer.citations[0]!
  const narrow = w < 560
  const bar = narrow ? 58 : 84
  const count = answer.trace.candidates.length
  const pitch = Math.min(narrow ? 46 : 70, (h - bar) / count)
  // The question and what is under it sit in the middle of the stage together.
  const lead = Math.max(0, Math.floor((h - bar - Math.max(pitch * count, gridHeight(passages.length, w, h - bar, narrow))) / 2))
  const top = lead + bar
  const pageW = Math.floor(Math.min(w * (narrow ? 0.86 : 0.56), h / PAGE_RATIO))
  const pageH = pageW * PAGE_RATIO
  const sheet = useRef<HTMLDivElement>(null)
  const [found, setFound] = useState<Map<string, Box>>(new Map())

  const measure = useCallback(() => {
    const text = sheet.current?.querySelector<HTMLElement>('.page__text')
    if (!text) return
    const next = new Map<string, Box>()
    for (const p of passages) {
      if (p.documentId !== cited.documentId || p.page !== cited.page) continue
      const lines = [...locate(text, p.headingPath.at(-1) ?? ''), ...locate(text, p.text)]
      if (lines.length) next.set(p.id, around(lines))
    }
    setFound(next)
  }, [passages, cited])

  const candidates = answer.trace.candidates
  const cells = useMemo(() => grid(passages.length, w, h - bar, narrow, top), [passages.length, w, h, bar, narrow, top])
  const rows = (rank: number): Box => ({ left: 0, top: top + (rank - 1) * pitch, width: w, height: pitch - (narrow ? 5 : 8) })
  const byFused = [...candidates].sort((a, b) => a.fusedRank - b.fusedRank)

  // On a phone the answer sits over the foot of the page, so the page moves up to show the quoted lines.
  const quoted = found.get(cited.passageId)
  const centred = (w - pageW) / 2
  const pageX = useTransform(progress, [0.32, 0.33], [centred, narrow ? centred : w - pageW])
  const lifted = narrow && quoted ? Math.min(0, h * 0.3 - (quoted.top + quoted.height / 2)) : (h - pageH) / 2
  const pageY = useTransform(progress, [0.32, 0.33], [(h - pageH) / 2, lifted])
  const pageOpacity = useTransform(progress, [T.lift[0], 0.27, T.tie[0], T.tie[1]], [1, 0, 0, 1])
  const scanY = useTransform(progress, [...T.scan], [0, pageH])
  const scanOpacity = useTransform(progress, [0, T.scan[0], T.scan[1] - 0.01, T.scan[1]], [0, 1, 1, 0])
  const answerOpacity = useTransform(progress, [T.tie[0] + 0.02, T.tie[1]], [0, 1])
  const answerY = useTransform(progress, [T.tie[0] + 0.02, T.tie[1]], [40, 0], { ease: easing })
  const askOpacity = useTransform(progress, [T.ask[0], T.ask[1], T.tie[0], T.tie[0] + 0.03], [0, 1, 1, 0])
  const askY = useTransform(progress, [...T.ask], [lead - 24, lead], { ease: easing })
  const wordsOn = useTransform(progress, [T.words[0] - 0.01, T.words[0], T.similar[0] - 0.01, T.similar[0], T.similar[1], T.similar[1] + 0.01], [0.35, 1, 1, 0.35, 0.35, 1])
  const similarOn = useTransform(progress, [T.similar[0] - 0.01, T.similar[0]], [0.35, 1])

  // The page slides without a real scroll, so tell the thread to follow it.
  useMotionValueEvent(progress, 'change', () => root.current?.dispatchEvent(new Event('scroll')))
  const tied = step === STEPS - 1
  const quotes = answer.citations.filter((c) => c.documentId === cited.documentId && c.page === cited.page).slice(0, narrow ? 1 : 2)
  const marks = useMemo(() => (tied ? quotes.map((c) => ({ n: c.n, quote: c.quote })) : []), [tied, quotes.length]) // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <>
      <motion.div className="film__page" ref={sheet} style={{ width: pageW, x: pageX, y: pageY, opacity: pageOpacity }}>
        <PageView client={demo} documentId={cited.documentId} page={cited.page} marks={marks} activeMark={tied ? cited.n : null} label={nameOf(cited.documentId)} onPlaced={measure} />
        <motion.div className="film__scan" style={{ y: scanY, opacity: scanOpacity }} />
      </motion.div>

      <motion.div className="film__ask" style={{ opacity: askOpacity, y: askY }}>
        <strong>{answer.trace.question}</strong>
        <span>
          <motion.i style={{ opacity: wordsOn }}>Same words</motion.i>
          <motion.i style={{ opacity: similarOn }}>Similar wording</motion.i>
        </span>
      </motion.div>

      {passages.map((p, i) => {
        const candidate = candidates.find((c) => c.passage.id === p.id)
        const box = found.get(p.id)
        return (
          <Card
            key={p.id} index={i} passage={p} progress={progress} cell={cells[i]!} candidate={candidate}
            from={box && { ...box, left: box.left + centred, top: box.top + (h - pageH) / 2 }}
            scannedAt={box ? T.scan[0] + (T.scan[1] - T.scan[0]) * Math.min(1, (box.top + box.height) / pageH) : 0}
            fused={candidate && rows(byFused.indexOf(candidate) + 1)} ranked={candidate && rows(candidate.rerankRank)}
            tagAt={box && !narrow ? pageW - box.left + 12 : undefined}
            where={`${nameOf(p.documentId)}, page ${p.page}`}
          />
        )
      })}

      <motion.div className="film__answer" data-narrow={narrow || undefined} style={{ width: narrow ? w : w - pageW - 56, opacity: answerOpacity, y: answerY }}>
        <h3>{answer.trace.question}</h3>
        <AnimatePresence>
          {tied && (
            <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.3 }}>
              <AnswerText source="film" active={cited.n} onPick={() => {}} segments={quotes.map((c) => ({ text: c.quote, citation: c }))} describe={(c) => `${nameOf(c.documentId)}, page ${c.page}`} />
            </motion.div>
          )}
        </AnimatePresence>
      </motion.div>
      {tied && <Threads container={root} source="film" active={cited.n} />}
    </>
  )
}

interface CardProps {
  index: number
  passage: Passage
  progress: MotionValue<number>
  /** Its outline on the scanned page. Passages from other pages have none. */
  from?: Box
  scannedAt: number
  cell: Box
  candidate?: Candidate
  fused?: Box
  ranked?: Box
  /** How far right of the outline its name goes, so it hangs beside the page and covers nothing. */
  tagAt?: number
  where: string
}

/** One passage, the same element from the page to the ranking, so the eye can follow it. */
function Card({ index, passage, progress, from, scannedAt, cell, candidate, fused, ranked, tagAt, where }: CardProps) {
  const jitter = (index % 7) * 0.006
  const stops: [number, Box][] = [[T.lift[0] + jitter / 2, from ?? cell], [T.lift[1] - 0.02 + jitter / 2, cell]]
  if (fused && ranked) stops.push([T.line[0], cell], [T.line[1], fused], [T.sort[0], fused], [T.sort[1], ranked])
  const at = stops.map(([t]) => t)
  const x = useTransform(progress, at, stops.map(([, b]) => b.left), { ease: easing })
  const y = useTransform(progress, at, stops.map(([, b]) => b.top), { ease: easing })
  const width = useTransform(progress, at, stops.map(([, b]) => b.width), { ease: easing })
  const height = useTransform(progress, at, stops.map(([, b]) => b.height), { ease: easing })

  const appears = from ? scannedAt : 0.24 + jitter
  const wakes = candidate ? (candidate.keywordRank ? T.words[0] : T.similar[0]) + jitter / 3 : 0
  const opacity = useTransform(
    progress,
    candidate ? [appears, appears + 0.02, T.tie[0], T.tie[0] + 0.03] : [appears, appears + 0.02, T.ask[1], T.similar[1], T.line[0], T.line[0] + 0.03],
    candidate ? [0, 1, 1, 0] : [0, 1, 1, 0.3, 0.3, 0],
  )
  const scale = useTransform(progress, [appears, appears + 0.03], [from ? 1 : 0.7, 1], { ease: easing })
  const solid = useTransform(progress, [T.lift[0] - 0.015, T.lift[0] + 0.01], [from ? 0 : 1, 1])
  const tag = useTransform(progress, [T.lift[0], T.lift[0] + 0.03], [1, 0])
  const small = useTransform(progress, [T.lift[0] + 0.05, T.lift[1], T.line[0], T.line[0] + 0.03], [0, 1, 1, 0])
  const lit = useTransform(progress, [wakes, wakes + 0.02, T.line[1], T.sort[0]], candidate ? [0, 1, 1, 0] : [0, 0, 0, 0])
  const row = useTransform(progress, [T.line[0] + 0.03, T.line[1]], [0, 1])
  const score = useTransform(progress, [T.sort[0], T.sort[1]], [0, candidate?.rerankScore ?? 0], { ease: easing })
  const marked = useTransform(progress, [T.sort[1] - 0.02, T.sort[1]], [0, 1])

  return (
    <motion.div className="bit" data-mark={candidate?.citation ?? undefined} data-candidate={candidate ? true : undefined} style={{ x, y, width, height, opacity, scale }}>
      <motion.span className="bit__solid" style={{ opacity: solid }} />
      <motion.span className="bit__small" style={{ opacity: small }}>{passage.text}</motion.span>
      {tagAt !== undefined && <motion.b className="bit__tag" style={{ left: tagAt, opacity: tag }}>{passageName(passage)}</motion.b>}
      {candidate && (
        <>
          <motion.span className="bit__lit" style={{ opacity: lit }} />
          {candidate.citation && <motion.span className="bit__marked" style={{ opacity: marked }} />}
          <motion.span className="bit__row" style={{ opacity: row }}>
            <span className="bit__name"><strong>{passageName(passage)}</strong><small>{where}</small></span>
            <span className="bit__bar"><motion.i style={{ scaleX: score }} /></span>
          </motion.span>
        </>
      )}
    </motion.div>
  )
}

function around(lines: Box[]): Box {
  const left = Math.min(...lines.map((l) => l.left)) - 9
  const top = Math.min(...lines.map((l) => l.top)) - 3
  return {
    left, top,
    width: Math.max(...lines.map((l) => l.left + l.width)) + 9 - left,
    height: Math.max(...lines.map((l) => l.top + l.height)) + 4 - top,
  }
}

function cellSize(n: number, w: number, h: number, narrow: boolean) {
  const columns = narrow ? 6 : 8
  const gap = narrow ? 7 : 12
  const width = (w - gap * (columns - 1)) / columns
  const lines = Math.ceil(n / columns)
  return { columns, gap, lines, width, height: Math.min(width * 1.3, (h - gap * (lines - 1)) / lines) }
}

function gridHeight(n: number, w: number, h: number, narrow: boolean): number {
  const { lines, height, gap } = cellSize(n, w, h, narrow)
  return lines * height + (lines - 1) * gap
}

function grid(n: number, w: number, h: number, narrow: boolean, top: number): Box[] {
  const { columns, gap, width, height } = cellSize(n, w, h, narrow)
  return Array.from({ length: n }, (_, i) => ({ left: (i % columns) * (width + gap), top: top + Math.floor(i / columns) * (height + gap), width, height }))
}
