import type { PDFDocumentProxy, PDFWorker } from 'pdfjs-dist'
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url'

let library: Promise<typeof import('pdfjs-dist')> | null = null

let worker: PDFWorker | null = null

export function loadPdfjs() {
  library ??= import('pdfjs-dist').then((pdfjs) => {
    pdfjs.GlobalWorkerOptions.workerSrc = workerUrl
    return pdfjs
  })
  return library
}

type PdfSource = { data: ArrayBuffer } | { url: string; headers: Record<string, string> }

export async function openPdf(source: PdfSource): Promise<PDFDocumentProxy> {
  const pdfjs = await loadPdfjs()
  // One worker for every open document, instead of one each.
  worker ??= new pdfjs.PDFWorker()
  const from =
    'data' in source
      ? // pdf.js hands the buffer to its worker, which empties it here, so give it a copy.
        { data: source.data.slice(0) }
      : // Only the parts needed for the page on screen are fetched.
        { url: source.url, httpHeaders: source.headers, rangeChunkSize: 512 * 1024, disableAutoFetch: true, disableStream: true }
  return pdfjs.getDocument({ ...from, worker, standardFontDataUrl: '/pdfjs/standard_fonts/' }).promise
}
