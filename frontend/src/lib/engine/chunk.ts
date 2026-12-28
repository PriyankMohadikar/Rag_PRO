import type { Passage } from '@/lib/api/types'
import { sentences } from './text'

export interface Line {
  text: string
  /** Glyph height, used to tell headings from body text. */
  size: number
  page: number
}

const NUMBERED = /^(\d+(?:\.\d+)*)\.?\s+\S/
const MAX_WORDS = 130

/** Splits a document at its headings, and long sections at sentence ends. */
export function chunk(documentId: string, documentName: string, lines: Line[]): Passage[] {
  const bodySize = mostCommon(lines)
  const passages: Passage[] = []
  let path: { depth: number; title: string }[] = []
  let buffer: string[] = []
  let page = 1
  let headingSize: number | null = null

  const flush = () => {
    const text = buffer.join(' ').replace(/\s+/g, ' ').trim()
    buffer = []
    if (text.split(' ').length < 6) return
    let part: string[] = []
    const emit = () => {
      if (!part.length) return
      const headingPath = path.length ? path.map((h) => h.title) : [documentName]
      passages.push({ id: `${documentId}-${passages.length}`, documentId, page, headingPath, text: part.join(' ') })
      part = []
    }
    for (const s of sentences(text)) {
      if (part.length && `${part.join(' ')} ${s}`.split(' ').length > MAX_WORDS) emit()
      part.push(s)
    }
    emit()
  }

  for (const line of lines) {
    if (line.page !== page) {
      flush()
      page = line.page
    }
    const markdown = line.text.match(/^(#{1,4})\s+(.+)$/)
    const numbered = line.text.match(NUMBERED)
    const looksLikeHeading = line.text.length < 90 && !/[.,;:]$/.test(line.text)
    if (markdown || (looksLikeHeading && (line.size > bodySize * 1.12 || (numbered && line.size !== bodySize)))) {
      const parent = path.at(-1)
      if (parent && headingSize === line.size && !markdown && !numbered) {
        parent.title += ` ${line.text}`
        continue
      }
      flush()
      headingSize = line.size
      const depth = markdown ? markdown[1]!.length : numbered ? numbered[1]!.split('.').length : 1
      path = [...path.filter((h) => h.depth < depth), { depth, title: markdown ? markdown[2]! : line.text }]
    } else if (line.size >= bodySize * 0.9) {
      buffer.push(line.text)
      headingSize = null
    }
  }
  flush()
  return passages
}

function mostCommon(lines: Line[]): number {
  const weight = new Map<number, number>()
  for (const l of lines) weight.set(l.size, (weight.get(l.size) ?? 0) + l.text.length)
  return [...weight].sort((a, b) => b[1] - a[1])[0]?.[0] ?? 0
}
