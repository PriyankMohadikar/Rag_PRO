import { motion } from 'motion/react'
import type { Citation } from '@/lib/api/types'
import { settle } from '@/lib/motion'
import './answer.css'

interface Props {
  source: string
  segments: { text: string; citation: Citation | null }[]
  active: number | null
  onPick: (citation: Citation) => void
  describe: (citation: Citation) => string
}

/** Each cited sentence is lit and numbered in the margin, where its thread starts. */
export function AnswerText({ source, segments, active, onPick, describe }: Props) {
  return (
    <div className="answer">
      {segments.map(({ text, citation }, i) =>
        citation ? (
          <div key={i} className="answer__row" data-mark={citation.n} data-active={citation.n === active || undefined}>
            <p onClick={() => !window.getSelection()?.toString() && onPick(citation)}>
              <mark>{text}</mark>
            </p>
            <motion.button
              type="button" className="tag answer__number" data-anchor={`${source}:${citation.n}`}
              initial={{ opacity: 0, scale: 0.8 }} animate={{ opacity: 1, scale: 1 }} transition={settle} whileTap={{ scale: 0.92 }}
              aria-pressed={citation.n === active}
              aria-label={`Source ${citation.n}: ${describe(citation)}`}
              onClick={() => onPick(citation)}
            >
              {citation.n}
            </motion.button>
          </div>
        ) : (
          <div key={i} className="answer__row">
            <p>{text}</p>
          </div>
        ),
      )}
    </div>
  )
}
