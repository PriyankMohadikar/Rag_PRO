import { AnimatePresence, motion } from 'motion/react'
import { useState } from 'react'
import { useMemora } from '@/app/store'
import type { Answer, Candidate, Citation, StageId } from '@/lib/api/types'
import { count, ms, passageName } from '@/lib/format'
import { easeOut } from '@/lib/motion'
import { RankChart } from './RankChart'
import { cacheSentence, SimilarityBar } from './SimilarityBar'
import { SubjectPicker } from './SubjectPicker'
import { nameIn, useSubject } from './useSubject'
import './xray.css'

const STAGES: Record<StageId, string> = {
  rewrite: 'Read the question',
  cache: 'Check earlier answers',
  search: 'Search',
  rerank: 'Rerank',
  answer: 'Write the answer',
}

export default function XrayView() {
  const subject = useSubject()
  return (
    <div className="view">
      <div className="view__in">
        <h1 className="view__title">X-ray</h1>
        <p className="view__lede">The full record of one answer: what was searched, what moved up or down, and what it cost.</p>
        {subject && (
          <>
            <SubjectPicker turnId={subject.turnId} question={subject.answer.trace.question} />
            <Report key={subject.answer.id} answer={subject.answer} documentName={nameIn(subject.documents)} isExample={!subject.turnId} />
          </>
        )}
      </div>
    </div>
  )
}

function Report({ answer, documentName, isExample }: { answer: Answer; documentName: (id: string) => string; isExample: boolean }) {
  const openReader = useMemora((s) => s.openReader)
  const { trace, citations } = answer
  const [picked, setPicked] = useState<Candidate | null>(trace.candidates.find((c) => c.citation) ?? trace.candidates[0] ?? null)
  const total = trace.stages.reduce((sum, s) => sum + s.ms, 0)
  const beside = citations.filter((c) => trace.candidates.every((x) => x.passage.id !== c.passageId))
  const reused = trace.cache.outcome === 'exact' || trace.cache.outcome === 'similar'

  return (
    <motion.div className="report" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
      <section className="report__time">
        <h2>{ms(total)} from question to answer</h2>
        <Timeline stages={trace.stages} total={total} />
        <p className="quiet">
          {trace.llmCalls === 0 ? 'No language model calls.' : `${count(trace.llmCalls, 'language model call')}, ${trace.tokens.toLocaleString()} tokens.`}
          {trace.engine === 'demo' && ' This ran in your browser, which quotes sentences instead of writing with a language model, and compares wording instead of meaning.'}
        </p>
      </section>

      <section className="report__cache">
        <h2>{reused ? 'An earlier answer was reused' : 'Answered from scratch'}</h2>
        <p>{cacheSentence(answer)}</p>
        {trace.cache.outcome !== 'exact' && <SimilarityBar cache={trace.cache} />}
        {trace.rewritten && <p className="report__rewrite"><span className="quiet">Searched as</span> {trace.standaloneQuestion}</p>}
      </section>

      {trace.candidates.length > 0 && (
        <section className="report__search">
          <h2>How the passages moved</h2>
          <p className="quiet">
            {reused
              ? 'This search ran when the answer was first written.'
              : `${count(trace.passagesSearched, 'passage')} searched, ${trace.candidates.length} compared closely, ${citations.length || 'none'} quoted.`}{' '}
            Follow a line from left to right. The coloured ones were quoted.
            {beside.length > 0 && ` Not in the list: quote ${beside.map((c) => c.n).join(' and ')}, from right beside a found passage in the same section.`}
          </p>
          <div className="report__pair">
            <RankChart
              candidates={trace.candidates} similarityLabel={trace.engine === 'demo' ? 'Wording' : 'Meaning'}
              documentName={documentName} selected={picked?.passage.id} onPick={setPicked}
            />
            <div className="passage" data-mark={picked?.citation ?? undefined}>
              <AnimatePresence mode="popLayout" initial={false}>
                {picked && (
                  <motion.div key={picked.passage.id} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0, transition: { duration: 0.1 } }}>
                    <h3>{picked.citation && <span className="tag">{picked.citation}</span>}{passageName(picked.passage)}</h3>
                    <p className="quiet">{documentName(picked.passage.documentId)}, page {picked.passage.page}</p>
                    <blockquote><Quoted text={picked.passage.text} citation={citations.find((c) => c.n === picked.citation)} /></blockquote>
                    {!isExample && (
                      <button type="button" className="button button--soft button--small" onClick={() => openReader({ documentId: picked.passage.documentId, page: picked.passage.page })}>
                        Open page {picked.passage.page}
                      </button>
                    )}
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
          </div>
        </section>
      )}
    </motion.div>
  )
}

/** The passage, with the quoted words lit. */
function Quoted({ text, citation }: { text: string; citation?: Citation }) {
  const at = citation ? text.indexOf(citation.quote) : -1
  if (at < 0) return text
  return <>{text.slice(0, at)}<mark>{citation!.quote}</mark>{text.slice(at + citation!.quote.length)}</>
}

/** Each step starts where the one before it ended. */
function Timeline({ stages, total }: { stages: Answer['trace']['stages']; total: number }) {
  let start = 0
  return (
    <dl className="timeline">
      {stages.map((s, i) => {
        const from = total ? start / total : 0
        const share = total ? s.ms / total : 0
        start += s.ms
        return (
          <div key={s.id}>
            <dt>{STAGES[s.id]}</dt>
            <dd className="timeline__track">
              {/* Never thinner than a hair, so a quick step still shows where it happened. */}
              <motion.i style={{ left: `${Math.min(from, 0.99) * 100}%`, width: `${Math.max(share, 0.008) * 100}%` }} initial={{ scaleX: 0 }} animate={{ scaleX: 1 }} transition={{ duration: 0.4, ease: easeOut, delay: 0.1 + i * 0.07 }} />
            </dd>
            <dd>{ms(s.ms)}</dd>
          </div>
        )
      })}
    </dl>
  )
}
