import { motion, useMotionTemplate, useReducedMotion, useScroll, useTransform, type MotionValue } from 'motion/react'
import { useRef } from 'react'

const BEFORE = 'An answer is only useful if you can check it. Memora ties every sentence to'
const LIT = 'the exact line it came from.'
const AFTER = 'A claim without a source is left out.'

const words = [...BEFORE.split(' '), ...LIT.split(' '), ...AFTER.split(' ')]
const litFrom = BEFORE.split(' ').length
const litTo = litFrom + LIT.split(' ').length

/** Fills in as it is read. The highlighter marks the one thing the page is about. */
export function Statement() {
  const text = useRef<HTMLParagraphElement>(null)
  const still = useReducedMotion()
  const { scrollYProgress } = useScroll({ target: text, offset: ['start 0.85', 'end 0.5'] })
  const at = (i: number) => (i / words.length) * 0.94
  const strokeFrom = at(litFrom + 1)
  const strokeTo = at(litTo) + 0.05
  const stroke = useTransform(scrollYProgress, [strokeFrom, strokeTo], ['0%', '100%'])
  const backgroundSize = useMotionTemplate`${stroke} 72%`
  /** When the stroke is halfway over a word. From then on it is dark on yellow, in either theme. */
  const crossed = (i: number) => {
    const before = words.slice(litFrom, i).join(' ').length + words[i]!.length / 2
    return strokeFrom + (strokeTo - strokeFrom) * (before / LIT.length)
  }
  const word = (from: number, to: number) =>
    words.slice(from, to).map((w, k) => {
      const i = from + k
      return <Word key={i} text={w} start={at(i)} crossed={from === litFrom ? crossed(i) : null} progress={scrollYProgress} still={Boolean(still)} />
    })

  return (
    <section className="statement">
      <p ref={text}>
        {word(0, litFrom)}
        <motion.mark style={still ? undefined : { backgroundSize }}>{word(litFrom, litTo)}</motion.mark>{' '}
        {word(litTo, words.length)}
      </p>
    </section>
  )
}

function Word({ text, start, crossed, progress, still }: { text: string; start: number; crossed: number | null; progress: MotionValue<number>; still: boolean }) {
  const opacity = useTransform(progress, [start, start + 0.06], [0.16, 1])
  const color = useTransform(progress, (v) => (crossed !== null && (still || v >= crossed) ? 'var(--mark-ink)' : 'inherit'))
  return <><motion.span style={still ? { color } : { opacity, color }}>{text}</motion.span> </>
}
