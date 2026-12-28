import { readFileSync } from 'node:fs'
import { getDocument } from 'pdfjs-dist/legacy/build/pdf.mjs'
import { beforeAll, describe, expect, it } from 'vitest'
import type { Answer, Passage } from '@/lib/api/types'
import { extractLines } from '@/lib/pdf/extract'
import { chunk } from './chunk'
import { DemoEngine } from './engine'

const FILES = ['employee-handbook', 'fathom-3-field-manual', 'travel-and-expenses']
let passages: Passage[] = []

beforeAll(async () => {
  for (const f of FILES) {
    const data = new Uint8Array(readFileSync(`public/samples/${f}.pdf`))
    const pdf = await getDocument({ data, verbosity: 0 }).promise
    passages.push(...chunk(f, f, await extractLines(pdf as never)))
  }
})

const fresh = () => {
  const e = new DemoEngine()
  e.setPassages(passages)
  return e
}
async function ask(e: DemoEngine, question: string, history: string[] = [], skipCache = false): Promise<Answer> {
  for await (const ev of e.ask({ question, history, skipCache })) if (ev.type === 'done') return ev.answer
  throw new Error('no answer')
}

describe('chunking', () => {
  it('keeps the heading path and page of each section', () => {
    const p = passages.find((x) => x.text.includes("seven days'"))
    expect(p?.headingPath).toEqual(['4. Leaving Tarnwick', '4.1 Notice during probation'])
    expect(p?.page).toBe(3)
  })
  it('joins a title that wraps onto two lines', () => {
    const lines = [{ text: 'Travel and Expenses', size: 25, page: 1 }, { text: 'Policy', size: 25, page: 1 }, { text: 'Read this before you book anything, please.', size: 11, page: 1 }]
    expect(chunk('t', 't', lines)[0]?.headingPath).toEqual(['Travel and Expenses Policy'])
  })
})

describe('answers', () => {
  it.each([
    ['How much notice do I give during probation?', "seven days' written notice"],
    ['How much notice do I give after probation?', 'two months'],
    ['How long does the battery last?', '60 hours'],
    ['What does error E7 mean?', 'calibration has expired'],
    ['Can I book a first-class train ticket?', 'longer than three hours'],
    ['How many days of holiday do I get?', '26 days'],
    ['What is the hotel limit?', '140 euros'],
    ['How deep can the sensor go?', '30 metres'],
    ['How long is the warranty?', 'three years'],
    ['How much can I claim for meals?', '45 euros'],
  ])('%s', async (q, expected) => {
    const a = await ask(fresh(), q)
    expect(a.kind).toBe('answer')
    expect(a.segments[0]?.text).toContain(expected)
  })

  it.each(['Can I bring my dog to the office?', 'Who won the 2022 World Cup?', 'What is the CEO’s salary?'])(
    'refuses: %s',
    async (q) => expect((await ask(fresh(), q)).kind).toBe('not-found'),
  )

  it('does not start a quote with a sentence that leans on the one before', async () => {
    const a = await ask(fresh(), 'Do I need approval before I book a hotel?')
    expect(a.segments[0]?.text).toMatch(/^Trips that cost less than 500 euros/)
  })

  it('quotes identical text once when two documents contain it', async () => {
    const e = new DemoEngine()
    e.setPassages([...passages, ...passages.map((p) => ({ ...p, id: `copy-${p.id}`, documentId: 'copy' }))])
    const quotes = (await ask(e, 'Do I need approval before I book a hotel?')).citations.map((c) => c.quote)
    expect(new Set(quotes).size).toBe(quotes.length)
  })

  it('quotes text that exists word for word in the passage', async () => {
    const a = await ask(fresh(), 'How do I charge the logger?')
    for (const c of a.citations) expect(passages.find((p) => p.id === c.passageId)?.text).toContain(c.quote)
  })
})

describe('follow-ups', () => {
  it('rewrites "what about" against the previous question', async () => {
    const a = await ask(fresh(), 'What about after probation?', ['How much notice do I give during probation?'])
    expect(a.trace.standaloneQuestion).toBe('How much notice do I give after probation?')
    expect(a.segments[0]?.text).toContain('two months')
  })
  it('asks what a dangling pronoun means when there is no history', async () => {
    expect((await ask(fresh(), 'How long does it last?')).kind).toBe('clarify')
  })
})

describe('cache', () => {
  const first = 'How much notice do I give during probation?'
  it('reuses the same and a reworded question', async () => {
    const e = fresh()
    await ask(e, first)
    expect((await ask(e, first)).trace.cache.outcome).toBe('exact')
    expect((await ask(e, 'What notice must I give during my probation?')).trace.cache.outcome).toBe('similar')
  })
  it('refuses a look-alike question that needs different evidence', async () => {
    const e = fresh()
    await ask(e, first)
    const a = await ask(e, 'How much notice do I give after probation?')
    expect(a.trace.cache.outcome).toBe('rejected')
    expect(a.segments[0]?.text).toContain('two months')
  })
  it('does not reuse an answer about a different error code or a different rule in the same section', async () => {
    const e = fresh()
    await ask(e, 'What does error E7 mean?')
    expect((await ask(e, 'What does error E4 mean?')).segments[0]?.text).toContain('cable is not seated')
    await ask(e, 'Can I book a first-class train ticket?')
    expect((await ask(e, 'Can I book a business class flight?')).segments[0]?.text).toContain('economy')
  })
  it('empties when the documents change', async () => {
    const e = fresh()
    await ask(e, first)
    e.setPassages(passages)
    expect((await ask(e, first)).trace.cache.outcome).toBe('miss')
  })
})
