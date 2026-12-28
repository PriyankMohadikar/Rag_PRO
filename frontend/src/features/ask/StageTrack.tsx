import { AnimatePresence, motion } from 'motion/react'
import type { StageId } from '@/lib/api/types'

const STAGES: { id: StageId; doing: string }[] = [
  { id: 'rewrite', doing: 'Reading the question' },
  { id: 'cache', doing: 'Checking earlier answers' },
  { id: 'search', doing: 'Searching the documents' },
  { id: 'rerank', doing: 'Comparing the closest passages' },
  { id: 'answer', doing: 'Writing the answer' },
]

/** Live progress: the five steps an answer goes through, as they happen. */
export function StageTrack({ stage }: { stage: StageId | null }) {
  const at = STAGES.findIndex((s) => s.id === stage)
  const doing = STAGES[at]?.doing ?? 'Starting'
  return (
    <div className="track" role="status">
      <div className="track__line" aria-hidden="true">
        <i style={{ transform: `scaleX(${Math.max(0, at) / (STAGES.length - 1)})` }} />
        {STAGES.map((s, i) => <b key={s.id} data-state={i < at ? 'done' : i === at ? 'now' : undefined} />)}
      </div>
      <AnimatePresence mode="popLayout" initial={false}>
        <motion.p key={doing} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }}>{doing}</motion.p>
      </AnimatePresence>
    </div>
  )
}
