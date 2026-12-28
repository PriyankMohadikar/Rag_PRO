import { motion } from 'motion/react'
import { useEffect, useMemo, useState } from 'react'
import { cacheSentence, SimilarityBar } from '@/features/xray/SimilarityBar'
import type { Answer, Candidate } from '@/lib/api/types'
import { count, passageName } from '@/lib/format'
import { settle } from '@/lib/motion'

interface Props {
  answer: Answer
  documentName: (id: string) => string
}

const words = (text: string) => text.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? []

/** Becomes true a moment after the scene opens, so its "before" can be seen. */
function useAfter(ms: number) {
  const [passed, setPassed] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setPassed(true), ms)
    return () => clearTimeout(timer)
  }, [ms])
  return passed
}

export function QuestionScene({ answer: { trace } }: Props) {
  const typed = new Set(words(trace.question))
  return (
    <div className="s-question">
      {trace.rewritten && (
        <div>
          <p className="quiet">You typed</p>
          <p className="s-question__typed">{trace.question}</p>
        </div>
      )}
      <div>
        <p className="quiet">{trace.rewritten ? 'It searches for' : 'You typed, and it searches for'}</p>
        <p className="s-question__full">
          {trace.standaloneQuestion.split(' ').map((w, i) => {
            const added = trace.rewritten && words(w).some((x) => !typed.has(x))
            return (
              <motion.span key={i} data-added={added || undefined} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ ...settle, delay: 0.1 + 0.32 * (1 - 0.86 ** i) + (added ? 0.35 : 0) }}>
                {w}
              </motion.span>
            )
          })}
        </p>
      </div>
    </div>
  )
}

export function CacheScene({ answer }: Props) {
  const { cache } = answer.trace
  const reused = cache.outcome === 'exact' || cache.outcome === 'similar'
  return (
    <div className="s-cache">
      <p className="s-cache__verdict">{reused ? 'Yes, reused' : 'No, answer it from scratch'}</p>
      {cache.outcome !== 'exact' && <SimilarityBar cache={cache} />}
      <p>{cacheSentence(answer)}</p>
    </div>
  )
}

const MAX_DOTS = 220

/** One dot per passage. The ones either search found light up. */
export function SearchScene({ answer: { trace } }: Props) {
  const dots = useMemo(() => {
    const total = Math.max(trace.candidates.length, Math.min(MAX_DOTS, trace.passagesSearched))
    const found = new Map<number, Candidate>()
    // Spread evenly. Their real place in the documents isn't known here.
    trace.candidates.forEach((c, i) => found.set(Math.floor(((i * 0.618 + 0.13) % 1) * total), c))
    return Array.from({ length: total }, (_, i) => found.get(i) ?? null)
  }, [trace])
  const kind = (c: Candidate) => (c.keywordRank && c.similarityRank ? 'both' : c.keywordRank ? 'words' : 'meaning')
  const similar = trace.engine === 'demo' ? 'Similar wording' : 'Same meaning'
  let nth = 0

  return (
    <div className="s-search">
      <div className="s-search__dots" role="img" aria-label={`${trace.passagesSearched} passages searched, ${trace.candidates.length} kept.`}>
        {dots.map((c, i) => (
          <span key={i} data-found={c ? kind(c) : undefined}>
            {c && <motion.i initial={{ opacity: 0, scale: 0.5 }} animate={{ opacity: 1, scale: 1 }} transition={{ type: 'spring', duration: 0.5, bounce: 0.35, delay: 0.35 + nth++ * 0.08 }} />}
          </span>
        ))}
      </div>
      <ul className="s-search__key">
        <li data-found="words"><i />Same words</li>
        <li data-found="meaning"><i />{similar}</li>
        <li data-found="both"><i />Both</li>
      </ul>
      <p>{count(trace.passagesSearched, 'passage')} searched{trace.passagesSearched > MAX_DOTS && `, ${MAX_DOTS} drawn`}. The {trace.candidates.length} most promising go on.</p>
    </div>
  )
}

/** The finalists in search order, which then sort themselves by the second reading. */
export function RerankScene({ answer: { trace }, documentName }: Props) {
  const sorted = useAfter(1100)
  const kept = trace.candidates.slice(0, 6)
  const list = [...kept].sort((a, b) => (sorted ? a.rerankRank - b.rerankRank : a.fusedRank - b.fusedRank))
  if (!kept.length) return <p>Nothing was close enough to compare.</p>
  return (
    <ol className="s-rerank">
      {list.map((c) => (
        <motion.li key={c.passage.id} layout="position" transition={{ type: 'spring', duration: 0.7, bounce: 0.15 }} data-mark={sorted ? (c.citation ?? undefined) : undefined}>
          <span className="s-rerank__name">
            <strong>{passageName(c.passage)}</strong>
            <small className="quiet">{documentName(c.passage.documentId)}, page {c.passage.page}</small>
          </span>
          <span className="s-rerank__bar"><i style={{ transform: `scaleX(${sorted ? Math.max(0.01, c.rerankScore) : 0})` }} /></span>
          <span className="num s-rerank__score" style={{ opacity: sorted ? 1 : 0 }}>{c.rerankScore.toFixed(2)}</span>
        </motion.li>
      ))}
    </ol>
  )
}

export function AnswerScene({ answer: { segments, citations }, documentName }: Props) {
  return (
    <div className="s-answer">
      {segments.map((s, i) => {
        const c = citations.find((x) => x.n === s.citation)
        return (
          <div key={i} className="s-answer__row" data-mark={c?.n}>
            {c && (
              <motion.figure initial={{ opacity: 0, x: -14 }} animate={{ opacity: 1, x: 0 }} transition={{ ...settle, delay: i * 0.45 }}>
                <blockquote>{c.quote}</blockquote>
                <figcaption className="quiet">{documentName(c.documentId)}, page {c.page}</figcaption>
              </motion.figure>
            )}
            <motion.p initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ ...settle, delay: 0.3 + i * 0.45 }}>
              {c && <span className="tag">{c.n}</span>}
              <span>{s.text}</span>
            </motion.p>
          </div>
        )
      })}
    </div>
  )
}
