import { useEffect, useState } from 'react'
import { activeTurn, useMemora } from '@/app/store'
import type { Answer, LibraryDocument } from '@/lib/api/types'
import { loadExamples, type Examples } from '@/lib/example'

export interface Subject {
  answer: Answer
  documents: LibraryDocument[]
  /** Null when this is the built-in example. */
  turnId: string | null
}

const explained = (answer: Answer | null | undefined): answer is Answer => !!answer && answer.kind !== 'clarify'

/** The answer to explain: the visitor's current one, their latest, or a worked example until they ask something. */
export function useSubject(): Subject | null {
  const turns = useMemora((s) => s.turns)
  const active = useMemora(activeTurn)
  const documents = useMemora((s) => s.documents)
  const turn = explained(active?.answer) ? active : turns.findLast((t) => explained(t.answer))
  const [examples, setExamples] = useState<Examples | null>(null)
  const missing = !turn

  useEffect(() => {
    if (missing) loadExamples().then(setExamples, () => {})
  }, [missing])

  if (turn?.answer) return { answer: turn.answer, documents, turnId: turn.id }
  return examples && { answer: examples.rerank, documents: examples.documents, turnId: null }
}

export const nameIn = (documents: LibraryDocument[]) => (id: string) => documents.find((d) => d.id === id)?.name ?? 'Removed document'
