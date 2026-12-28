import { DemoClient } from './api/demoClient'
import type { Answer, LibraryDocument, Passage } from './api/types'

/**
 * Real questions answered by the in-browser engine on the sample documents.
 * The start page and "How it works" use these, so nothing there is a mock-up.
 */
export const demo = new DemoClient()

export const HERO_QUESTIONS = ['How much notice do I give during probation?', 'What does error E7 mean?', 'What is the hotel limit?']
export const RERANK_QUESTION = 'Do I need approval before I book a hotel?'
const LOOKALIKES = ['How much notice do I give during probation?', 'What is the notice period during probation?', 'How much notice do I give after probation?']

export interface Examples {
  documents: LibraryDocument[]
  passages: Passage[]
  hero: Answer[]
  rerank: Answer
  lookalikes: Answer[]
}

async function answer(question: string, skipCache = true): Promise<Answer> {
  for await (const e of demo.ask({ question, history: [], skipCache })) if (e.type === 'done') return e.answer
  throw new Error('No answer')
}

let prepared: Promise<Examples> | null = null

export function loadExamples(): Promise<Examples> {
  prepared ??= (async () => {
    const documents = await demo.listDocuments()
    const passages = await demo.listPassages()
    const lookalikes: Answer[] = []
    for (const q of LOOKALIKES) lookalikes.push(await answer(q, false))
    return { documents, passages, hero: await Promise.all(HERO_QUESTIONS.map((q) => answer(q))), rerank: await answer(RERANK_QUESTION, false), lookalikes }
  })().catch((error: unknown) => {
    prepared = null
    throw error
  })
  return prepared
}
