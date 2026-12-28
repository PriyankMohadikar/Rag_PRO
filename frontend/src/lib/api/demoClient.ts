import { chunk, type Line } from '@/lib/engine/chunk'
import { DemoEngine } from '@/lib/engine/engine'
import { extractLines } from '@/lib/pdf/extract'
import { openPdf } from '@/lib/pdf/pdf'
import type { AnswerEvent, AskOptions, DocumentSource, MemoraClient, LibraryDocument, Limits, Passage } from './types'

const SAMPLES = [
  { id: 'handbook', name: 'Employee Handbook', file: 'employee-handbook.pdf' },
  { id: 'fathom', name: 'Fathom 3 Field Manual', file: 'fathom-3-field-manual.pdf' },
  { id: 'travel', name: 'Travel and Expenses Policy', file: 'travel-and-expenses.pdf' },
]
const LIMITS: Limits = { maxUploadMb: 100, maxPages: 500, maxDocuments: 5, answerModel: null }
const TEXT_PAGE_CHARS = 1500

/** Problems the visitor can fix. The message is shown as is. */
class UploadProblem extends Error {}

/** Everything happens in this tab: uploads are never sent anywhere. */
export class DemoClient implements MemoraClient {
  readonly engine = 'demo' as const
  readonly accepts = ['.pdf', '.txt', '.md']

  private readonly rag = new DemoEngine()
  private readonly documents = new Map<string, LibraryDocument>()
  private readonly passages = new Map<string, Passage[]>()
  private readonly sources = new Map<string, DocumentSource>()
  private ready: Promise<void> | null = null

  async getLimits() {
    return LIMITS
  }

  async listDocuments() {
    this.ready ??= this.loadSamples().catch((error: unknown) => {
      this.ready = null
      throw error
    })
    await this.ready
    return [...this.documents.values()]
  }

  private async loadSamples() {
    const loaded = await Promise.all(
      SAMPLES.map(async (s) => {
        const response = await fetch(`/samples/${s.file}`)
        if (!response.ok) throw new Error(`Could not load ${s.name}.`)
        const data = await response.arrayBuffer()
        const pdf = await openPdf({ data })
        const passages = chunk(s.id, s.name, await extractLines(pdf))
        const doc: LibraryDocument = {
          id: s.id, name: s.name, fileType: 'pdf', origin: 'library', sizeBytes: data.byteLength,
          pages: pdf.numPages, pagesRead: pdf.numPages, status: 'ready',
        }
        void pdf.loadingTask.destroy()
        return { doc, passages, source: { kind: 'pdf', data } as const }
      }),
    )
    for (const { doc, passages, source } of loaded) {
      this.documents.set(doc.id, doc)
      this.passages.set(doc.id, passages)
      this.sources.set(doc.id, source)
    }
    this.reindex()
  }

  private reindex() {
    this.rag.setPassages([...this.passages.values()].flat())
  }

  async upload(file: File, onChange: (doc: Partial<LibraryDocument>) => void, signal: AbortSignal) {
    const extension = file.name.slice(file.name.lastIndexOf('.')).toLowerCase()
    let doc: LibraryDocument = {
      id: crypto.randomUUID(),
      name: file.name.replace(/\.[^.]+$/, ''),
      fileType: extension === '.pdf' ? 'pdf' : extension === '.md' ? 'md' : extension === '.docx' ? 'docx' : 'txt',
      origin: 'yours', sizeBytes: file.size, pages: 0, pagesRead: 0, status: 'reading',
    }
    const update = (change: Partial<LibraryDocument>) => {
      doc = { ...doc, ...change }
      onChange(doc)
    }
    update({})
    try {
      if (!this.accepts.includes(extension))
        throw new UploadProblem(extension === '.docx' ? 'Word files need the full backend. Save it as a PDF and add that.' : 'Add a PDF, TXT or MD file.')
      if (file.size > LIMITS.maxUploadMb * 1024 * 1024) throw new UploadProblem(`This file is over ${LIMITS.maxUploadMb} MB. Try a smaller one.`)
      if (this.mine() >= LIMITS.maxDocuments) throw new UploadProblem(`You can have ${LIMITS.maxDocuments} documents of your own at a time. Remove one first.`)
      const data = await file.arrayBuffer()
      const { lines, source } = extension === '.pdf' ? await this.readPdf(data, update) : readText(new TextDecoder().decode(data), update)
      const passages = chunk(doc.id, doc.name, lines)
      if (!passages.length) throw new UploadProblem('No text found. Scanned pages need text recognition (OCR) first.')
      if (signal.aborted) return
      this.sources.set(doc.id, source)
      this.passages.set(doc.id, passages)
      this.reindex()
      update({ status: 'ready' })
      this.documents.set(doc.id, doc)
    } catch (error) {
      update({ status: 'failed', error: error instanceof UploadProblem ? error.message : 'This file could not be opened. It may be damaged or password-protected.' })
    }
  }

  private mine() {
    return [...this.documents.values()].filter((d) => d.origin === 'yours').length
  }

  private async readPdf(data: ArrayBuffer, update: (c: Partial<LibraryDocument>) => void) {
    if (!new TextDecoder('latin1').decode(data.slice(0, 1024)).includes('%PDF-')) throw new UploadProblem('This isn’t a PDF, whatever its name says.')
    const pdf = await openPdf({ data })
    try {
      if (pdf.numPages > LIMITS.maxPages) throw new UploadProblem(`This PDF has ${pdf.numPages} pages. The limit is ${LIMITS.maxPages}.`)
      update({ pages: pdf.numPages })
      const lines = await extractLines(pdf, (pagesRead) => update({ pagesRead }))
      return { lines, source: { kind: 'pdf', data } as const }
    } finally {
      void pdf.loadingTask.destroy()
    }
  }

  async removeDocument(id: string) {
    this.documents.delete(id)
    this.passages.delete(id)
    this.sources.delete(id)
    this.reindex()
  }

  /** Every passage in the library, for the start page's picture of a search. */
  async listPassages(): Promise<Passage[]> {
    await this.listDocuments()
    return [...this.passages.values()].flat()
  }

  async getSource(id: string) {
    const source = this.sources.get(id)
    if (!source) throw new Error('This document is no longer in the library.')
    return source
  }

  async *ask(options: AskOptions): AsyncGenerator<AnswerEvent> {
    await this.listDocuments()
    yield* this.rag.ask(options)
  }
}

function readText(text: string, update: (c: Partial<LibraryDocument>) => void) {
  const pages: string[] = ['']
  for (const paragraph of text.replace(/\r\n/g, '\n').split(/\n{2,}/)) {
    if (pages.at(-1)!.length + paragraph.length > TEXT_PAGE_CHARS && pages.at(-1)) pages.push('')
    pages[pages.length - 1] += `${pages.at(-1) ? '\n\n' : ''}${paragraph}`
  }
  if (pages.length > LIMITS.maxPages) throw new UploadProblem(`This file runs to ${pages.length} pages. The limit is ${LIMITS.maxPages}.`)
  update({ pages: pages.length, pagesRead: pages.length })
  const lines: Line[] = pages.flatMap((p, i) =>
    p.split('\n').map((t) => t.trim()).filter(Boolean).map((t) => ({ text: t, size: 10, page: i + 1 })),
  )
  return { lines, source: { kind: 'text', pages } as const }
}
