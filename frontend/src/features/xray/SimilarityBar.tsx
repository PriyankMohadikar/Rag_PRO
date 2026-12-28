import { motion } from 'motion/react'
import type { Answer, CacheDecision } from '@/lib/api/types'
import { percent } from '@/lib/format'
import { glide } from '@/lib/motion'
import './similarity.css'

/** How alike two questions are, against the line they must pass to be compared further. */
export function SimilarityBar({ cache }: { cache: CacheDecision }) {
  if (cache.similarity === undefined) return null
  const enough = cache.similarity >= cache.threshold
  return (
    <div className="similarity" role="img" aria-label={`${percent(cache.similarity)} alike. ${percent(cache.threshold)} needed.`}>
      <div className="similarity__track" data-enough={enough || undefined}>
        <motion.i initial={{ scaleX: 0 }} whileInView={{ scaleX: cache.similarity }} viewport={{ once: true }} transition={glide} />
        <u style={{ left: percent(cache.threshold) }} />
      </div>
      <span>{percent(cache.similarity)} alike, {percent(cache.threshold)} needed</span>
    </div>
  )
}

export function cacheSentence({ trace: { cache } }: Answer): string {
  // The library's answers are shared, but the server never passes on what another visitor typed.
  const other = cache.nearestQuestion ? `“${cache.nearestQuestion}”` : 'a question another visitor asked.'
  switch (cache.outcome) {
    case 'exact':
      return 'This question was asked before, so the earlier answer was reused.'
    case 'similar':
      return `Reused the answer to ${other} Both questions lead to the same evidence.`
    case 'rejected':
      return `Close to ${other} but not asking for the same thing, so the earlier answer was not reused.`
    case 'skipped':
      return 'Earlier answers were ignored because you asked for a fresh one.'
    case 'miss':
      return cache.similarity === undefined ? 'No earlier answers to compare with.' : `Closest earlier question: ${other} Not alike enough to reuse.`
  }
}
