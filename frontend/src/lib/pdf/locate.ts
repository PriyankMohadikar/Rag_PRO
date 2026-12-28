export interface Box {
  left: number
  top: number
  width: number
  height: number
}

/**
 * Finds a quote inside rendered page text and returns one box per line,
 * relative to `root`. Whitespace and line-end hyphens are ignored, because
 * PDFs break words and lines wherever they like. So are the marks the backend
 * adds between table cells (|) and before powers (^).
 */
export function locate(root: HTMLElement, quote: string): Box[] {
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT)
  const at: { node: Text; offset: number }[] = []
  let page = ''
  while (walker.nextNode()) {
    const node = walker.currentNode as Text
    for (let i = 0; i < node.data.length; i++) {
      const c = node.data[i]!
      if (SKIP.test(c)) continue
      page += c.toLowerCase()
      at.push({ node, offset: i })
    }
  }
  const needle = [...quote].filter((c) => !SKIP.test(c)).join('').toLowerCase()
  const from = needle ? page.indexOf(needle) : -1
  if (from < 0) return []

  const range = document.createRange()
  const first = at[from]!
  const last = at[from + needle.length - 1]!
  range.setStart(first.node, first.offset)
  range.setEnd(last.node, last.offset + 1)

  const origin = root.getBoundingClientRect()
  const lines: Box[] = []
  for (const r of range.getClientRects()) {
    if (r.width < 1) continue
    const box = { left: r.left - origin.left, top: r.top - origin.top, width: r.width, height: r.height }
    const line = lines.find((l) => Math.abs(l.top - box.top) < box.height * 0.6)
    if (!line) lines.push(box)
    else {
      const right = Math.max(line.left + line.width, box.left + box.width)
      line.left = Math.min(line.left, box.left)
      line.width = right - line.left
    }
  }
  return lines
}

const SKIP = /[\s\u00ad\u2010|^-]/
