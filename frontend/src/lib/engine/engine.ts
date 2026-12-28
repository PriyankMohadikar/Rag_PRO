import type { Answer, AnswerEvent, AskOptions, CacheDecision, Candidate, Citation, Passage, StageId, Trace } from '@/lib/api/types'
import { PassageIndex } from './retrieval'
import { rewrite } from './rewrite'
import { cosine, normaliseQuestion, sentences, terms, vectorise, type Vector } from './text'

/** Low on purpose: word statistics score rewordings lower than embeddings do, and the evidence check does the real work. */
const CACHE_THRESHOLD = 0.55
/** Below this share of the question covered by the best passage, we say we don't know. */
const ANSWER_THRESHOLD = 0.38
const MAX_CITATIONS = 3

interface CachedAnswer {
  question: string
  vector: Vector
  evidence: string
  answer: Answer
}

/**
 * The demo engine. Retrieval, fusion, reranking, rewriting and caching are the
 * same steps the backend runs, done here with word statistics instead of
 * embeddings. It has no LLM, so answers are sentences quoted from the documents.
 */
export class DemoEngine {
  private index = new PassageIndex([])
  private cache: CachedAnswer[] = []

  /** Changing the documents empties the cache: old answers may no longer be right. */
  setPassages(passages: Passage[]) {
    this.index = new PassageIndex(passages)
    this.cache = []
  }

  async *ask({ question, history, skipCache }: AskOptions): AsyncGenerator<AnswerEvent> {
    const stages: Trace['stages'] = []
    const timed = <T>(id: StageId, run: () => T): T => {
      const start = performance.now()
      const result = run()
      stages.push({ id, ms: performance.now() - start })
      return result
    }
    const id = crypto.randomUUID()
    const finish = (
      partial: Pick<Answer, 'kind' | 'segments' | 'citations'>,
      trace: Pick<Trace, 'standaloneQuestion' | 'rewritten' | 'cache' | 'candidates'>,
    ): Answer => ({
      id,
      ...partial,
      trace: { engine: 'demo', question, passagesSearched: this.index.size, stages, llmCalls: 0, tokens: 0, ...trace },
    })

    yield { type: 'stage', stage: 'rewrite' }
    const rewritten = timed('rewrite', () => rewrite(question, history.at(-1)))
    if (rewritten.kind === 'clarify') {
      yield* this.emit(
        finish(
          { kind: 'clarify', segments: [{ text: `What does “${rewritten.word}” refer to? Name the thing you mean and ask again.`, citation: null }], citations: [] },
          { standaloneQuestion: question, rewritten: false, cache: { outcome: 'skipped', threshold: CACHE_THRESHOLD }, candidates: [] },
        ),
      )
      return
    }
    const standalone = rewritten.question
    const base = { standaloneQuestion: standalone, rewritten: rewritten.rewritten }

    yield { type: 'stage', stage: 'cache' }
    const vector = vectorise(standalone, this.index.idf)
    const lookup = timed('cache', () => this.nearest(standalone, vector))
    if (!skipCache && lookup?.exact) {
      yield* this.reuse(lookup.entry, { outcome: 'exact', nearestQuestion: lookup.entry.question, similarity: 1, threshold: CACHE_THRESHOLD }, base, finish)
      return
    }

    yield { type: 'stage', stage: 'search' }
    const candidates = timed('search', () => this.index.search(standalone))
    yield { type: 'stage', stage: 'rerank' }
    const composed = timed('rerank', () => this.compose(standalone, candidates))
    const evidence = composed.citations.map((c) => `${c.passageId}:${c.quote}`).join('|')

    let cache: CacheDecision = { outcome: skipCache ? 'skipped' : 'miss', threshold: CACHE_THRESHOLD }
    if (lookup && !skipCache) {
      const near = { nearestQuestion: lookup.entry.question, similarity: lookup.similarity, threshold: CACHE_THRESHOLD }
      if (lookup.similarity >= CACHE_THRESHOLD) {
        // Similar wording is not enough: both questions must lead to the same evidence.
        if (lookup.entry.evidence === evidence) {
          yield* this.reuse(lookup.entry, { outcome: 'similar', ...near }, base, finish)
          return
        }
        cache = { outcome: 'rejected', ...near }
      } else cache = { outcome: 'miss', ...near }
    }

    yield { type: 'stage', stage: 'answer' }
    const cited = timed('answer', () => markCited(candidates, composed.citations))
    const answer = finish(composed, { ...base, cache, candidates: cited })
    if (answer.kind === 'answer') {
      this.cache = this.cache.filter((c) => normaliseQuestion(c.question) !== normaliseQuestion(standalone))
      this.cache.push({ question: standalone, vector, evidence, answer })
    }
    yield* this.emit(answer)
  }

  private nearest(question: string, vector: Vector) {
    const key = normaliseQuestion(question)
    let best: { entry: CachedAnswer; similarity: number; exact: boolean } | null = null
    for (const entry of this.cache) {
      if (normaliseQuestion(entry.question) === key) return { entry, similarity: 1, exact: true }
      const similarity = cosine(vector, entry.vector)
      if (!best || similarity > best.similarity) best = { entry, similarity, exact: false }
    }
    return best
  }

  private *reuse(
    entry: CachedAnswer,
    cache: CacheDecision,
    base: Pick<Trace, 'standaloneQuestion' | 'rewritten'>,
    finish: (p: Pick<Answer, 'kind' | 'segments' | 'citations'>, t: Pick<Trace, 'standaloneQuestion' | 'rewritten' | 'cache' | 'candidates'>) => Answer,
  ): Generator<AnswerEvent> {
    const { kind, segments, citations, trace } = entry.answer
    yield* this.emit(finish({ kind, segments, citations }, { ...base, cache, candidates: trace.candidates }))
  }

  private *emit(answer: Answer): Generator<AnswerEvent> {
    for (const [index, s] of answer.segments.entries()) {
      yield { type: 'segment', index, text: s.text, citation: answer.citations.find((c) => c.n === s.citation) ?? null }
    }
    yield { type: 'done', answer }
  }

  /** Quotes the sentences that best cover the question, from the passages that ranked well. */
  private compose(question: string, candidates: Candidate[]): Pick<Answer, 'kind' | 'segments' | 'citations'> {
    const query = terms(question)
    const top = candidates[0]
    if (!top || top.rerankScore < ANSWER_THRESHOLD) {
      return {
        kind: 'not-found',
        segments: [{ text: 'Your documents don’t answer this. Nothing in them covers the question closely enough to quote.', citation: null }],
        citations: [],
      }
    }
    const citations: Citation[] = []
    const segments: Answer['segments'] = []
    for (const c of candidates) {
      if (citations.length === MAX_CITATIONS || c.rerankScore < Math.max(ANSWER_THRESHOLD, top.rerankScore * 0.82)) break
      const scored = sentences(c.passage.text).map((text, i) => {
        const own = new Set(terms(text))
        return { text, i, score: this.index.coverage(query, (t) => own.has(t)) }
      })
      const best = Math.max(...scored.map((s) => s.score))
      // When no sentence repeats the question's words, the heading matched: the opening sentence answers it.
      const chosen = best < 0.12 ? scored.slice(0, 1) : scored.filter((s) => s.score >= best * 0.7).slice(0, 2)
      const quote = withContext(joinNeighbours(chosen), scored.map((s) => s.text))
      if (citations.some((x) => x.quote === quote)) continue
      const n = citations.length + 1
      const { id, documentId, page, headingPath } = c.passage
      citations.push({ n, passageId: id, documentId, page, headingPath, quote })
      segments.push({ text: quote, citation: n })
    }
    return { kind: 'answer', segments, citations }
  }
}

/** A quote has to be one unbroken run of text, or it can't be highlighted on the page. */
function joinNeighbours(chosen: { text: string; i: number; score: number }[]): string {
  const [a, b] = chosen
  if (!a) return ''
  if (b && b.i === a.i + 1) return `${a.text} ${b.text}`
  return b && b.score > a.score ? b.text : a.text
}

const LEANS_BACK = /^(?:this|that|these|those|it|they|anything above|you can do this)\b/i

/** "Anything above that needs approval" means nothing without the sentence before it. */
function withContext(quote: string, all: string[]): string {
  const i = all.findIndex((s) => quote.startsWith(s))
  return i > 0 && LEANS_BACK.test(quote) ? `${all[i - 1]} ${quote}` : quote
}

function markCited(candidates: Candidate[], citations: Citation[]): Candidate[] {
  return candidates.map((c) => ({ ...c, citation: citations.find((x) => x.passageId === c.passage.id)?.n ?? null }))
}
