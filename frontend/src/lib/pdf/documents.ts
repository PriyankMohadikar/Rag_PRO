import type { PDFDocumentProxy } from 'pdfjs-dist'
import type { DocumentSource, MemoraClient } from '@/lib/api/types'
import { openPdf } from './pdf'

export type OpenDocument = { kind: 'pdf'; pdf: PDFDocumentProxy } | Extract<DocumentSource, { kind: 'text' }>

const opened = new WeakMap<MemoraClient, Map<string, Promise<OpenDocument>>>()

/** Each document is fetched and parsed once per client, however often its pages are shown. */
export function openDocument(client: MemoraClient, id: string): Promise<OpenDocument> {
  let known = opened.get(client)
  if (!known) opened.set(client, (known = new Map()))
  let doc = known.get(id)
  if (!doc) {
    doc = client.getSource(id).then(async (s) => (s.kind === 'pdf' ? { kind: 'pdf' as const, pdf: await openPdf(s) } : s))
    doc.catch(() => known.delete(id))
    known.set(id, doc)
  }
  return doc
}

/** Forgets a document, so a removed one can't be opened again from memory. */
export function closeDocument(client: MemoraClient, id: string) {
  const doc = opened.get(client)?.get(id)
  opened.get(client)?.delete(id)
  doc?.then((d) => (d.kind === 'pdf' ? d.pdf.loadingTask.destroy() : undefined)).catch(() => {})
}
