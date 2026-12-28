import { motion, useMotionTemplate, useReducedMotion, useScroll, useTransform } from 'motion/react'
import { useRef } from 'react'
import { SimilarityBar } from '@/features/xray/SimilarityBar'
import type { Answer } from '@/lib/api/types'
import type { Examples } from '@/lib/example'

/** Opens out of a capsule into a full-width field in the other theme's colours. */
export function Lookalikes({ shown }: { shown: Examples | null }) {
  const root = useRef<HTMLElement>(null)
  const still = useReducedMotion()
  const { scrollYProgress } = useScroll({ target: root, offset: ['start end', 'start 0.5'] })
  const inset = useTransform(scrollYProgress, [0, 1], [16, 0])
  const round = useTransform(scrollYProgress, [0, 0.8, 1], [200, 60, 0])
  const clipPath = useMotionTemplate`inset(0 ${inset}% round ${round}px)`

  return (
    <motion.section className="alike flip" ref={root} style={still ? undefined : { clipPath }}>
      <div className="alike__in">
        <div className="alike__say">
          <h2>Similar questions can need different answers.</h2>
          <p>
            Memora reuses an answer when a question comes back in other words. But “during probation” and “after probation” look almost the same and mean seven days or two months. So both questions must also lead to the same lines on the page.
          </p>
        </div>
        <ol className="alike__rows">
          {shown?.lookalikes.map((a, i) => (
            <motion.li key={i} initial={{ opacity: 0, y: still ? 0 : 44 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, amount: 0.4 }} transition={{ duration: 0.7, ease: [0.16, 1, 0.3, 1], delay: i * 0.07 }}>
              <h3>{a.trace.question}</h3>
              <SimilarityBar cache={a.trace.cache} />
              <p>{verdict(a)}</p>
            </motion.li>
          ))}
        </ol>
      </div>
    </motion.section>
  )
}

function verdict(a: Answer): string {
  if (a.trace.cache.outcome === 'similar') return 'Same evidence. The earlier answer is reused.'
  if (a.trace.cache.outcome === 'rejected') return 'Different evidence. Answered from scratch.'
  return 'Asked first, so it is answered and remembered.'
}
