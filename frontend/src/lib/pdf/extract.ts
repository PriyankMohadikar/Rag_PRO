import type { PDFDocumentProxy } from 'pdfjs-dist'
import type { Line } from '@/lib/engine/chunk'

/** Reads a PDF into lines of text, keeping the page and the glyph height of each. */
export async function extractLines(pdf: PDFDocumentProxy, onPage?: (page: number) => void): Promise<Line[]> {
  const lines: Line[] = []
  for (let page = 1; page <= pdf.numPages; page++) {
    const content = await (await pdf.getPage(page)).getTextContent()
    let current: Line | null = null
    let lastY: number | null = null
    for (const item of content.items) {
      if (!('str' in item)) continue
      const y = item.transform[5] as number
      const size = Math.round(item.height * 10) / 10
      if (item.str.trim()) {
        if (current && lastY !== null && Math.abs(y - lastY) < 2) current.text += item.str
        else {
          current = { text: item.str, size, page }
          lines.push(current)
        }
        lastY = y
      } else if (current && lastY !== null && Math.abs(y - lastY) < 2) current.text += item.str
    }
    onPage?.(page)
  }
  for (const l of lines) l.text = l.text.replace(/\s+/g, ' ').trim()
  return lines
}
