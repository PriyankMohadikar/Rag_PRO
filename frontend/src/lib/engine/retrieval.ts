import type { Candidate, Passage } from '@/lib/api/types'
import { cosine, sentences, terms, vectorise, type Vector } from './text'

interface Entry {
  passage: Passage
  counts: Map<string, number>
  length: number
  headingTerms: Set<string>
  sentenceTerms: Set<string>[]
  vector: Vector
}

const RRF_K = 60
const PER_LANE = 8

/** Hybrid retrieval over the passages: BM25 + vector cosine, fused with RRF, then reranked. */
export class PassageIndex {
  readonly size: number
  private readonly entries: Entry[]
  private readonly documentFrequency = new Map<string, number>()
  private readonly averageLength: number

  constructor(passages: Passage[]) {
    this.size = passages.length
    const tokenised = passages.map((p) => terms(`${p.headingPath.join(' ')} ${p.text}`))
    for (const ts of tokenised)
      for (const t of new Set(ts)) this.documentFrequency.set(t, (this.documentFrequency.get(t) ?? 0) + 1)
    this.averageLength = tokenised.reduce((n, t) => n + t.length, 0) / Math.max(1, tokenised.length)
    this.entries = passages.map((passage, i) => {
      const ts = tokenised[i]!
      const counts = new Map<string, number>()
      for (const t of ts) counts.set(t, (counts.get(t) ?? 0) + 1)
      return {
        passage,
        counts,
        length: ts.length,
        headingTerms: new Set(terms(passage.headingPath.join(' '))),
        sentenceTerms: sentences(passage.text).map((s) => new Set(terms(s))),
        vector: vectorise(`${passage.headingPath.join(' ')} ${passage.text}`, this.idf),
      }
    })
  }

  idf = (term: string): number => {
    const df = this.documentFrequency.get(term) ?? 0
    return Math.log(1 + (this.size - df + 0.5) / (df + 0.5))
  }

  private bm25(entry: Entry, query: string[]): number {
    let score = 0
    for (const t of query) {
      const tf = entry.counts.get(t) ?? 0
      if (tf) score += (this.idf(t) * tf * 2.2) / (tf + 1.2 * (0.25 + (0.75 * entry.length) / this.averageLength))
    }
    return score
  }

  /** Share of the question's meaning-bearing words that a set of terms covers, weighted by rarity. */
  coverage(query: string[], has: (term: string) => boolean): number {
    let hit = 0
    let total = 0
    for (const t of new Set(query)) {
      const w = this.idf(t)
      total += w
      if (has(t)) hit += w
    }
    return total ? hit / total : 0
  }

  private rerankScore(entry: Entry, query: string[]): number {
    const all = this.coverage(query, (t) => entry.counts.has(t))
    const heading = this.coverage(query, (t) => entry.headingTerms.has(t))
    const best = Math.max(0, ...entry.sentenceTerms.map((s) => this.coverage(query, (t) => s.has(t))))
    return 0.45 * all + 0.3 * best + 0.25 * heading
  }

  search(question: string): Candidate[] {
    const query = terms(question)
    const vector = vectorise(question, this.idf)
    const lane = (score: (e: Entry) => number) =>
      this.entries
        .map((entry) => ({ entry, score: score(entry) }))
        .filter((r) => r.score > 0)
        .sort((a, b) => b.score - a.score)
        .slice(0, PER_LANE)
        .map((r) => r.entry)

    const keyword = lane((e) => this.bm25(e, query))
    const similar = lane((e) => cosine(vector, e.vector))

    const rankIn = (list: Entry[], e: Entry) => {
      const i = list.indexOf(e)
      return i < 0 ? null : i + 1
    }
    const rrf = (e: Entry) =>
      [rankIn(keyword, e), rankIn(similar, e)].reduce<number>((sum, r) => sum + (r ? 1 / (RRF_K + r) : 0), 0)

    const fused = [...new Set([...keyword, ...similar])].sort((a, b) => rrf(b) - rrf(a)).slice(0, PER_LANE)
    const scored = fused.map((entry, i) => ({ entry, fusedRank: i + 1, score: this.rerankScore(entry, query) }))
    return scored
      .sort((a, b) => b.score - a.score || a.fusedRank - b.fusedRank)
      .map(({ entry, fusedRank, score }, i) => ({
        passage: entry.passage,
        keywordRank: rankIn(keyword, entry),
        similarityRank: rankIn(similar, entry),
        fusedRank,
        rerankRank: i + 1,
        rerankScore: score,
        citation: null,
      }))
  }
}
