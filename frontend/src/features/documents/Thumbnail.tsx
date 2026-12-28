import { useInView } from 'motion/react'
import { useEffect, useRef, useState } from 'react'
import { client } from '@/lib/api/client'
import { openDocument } from '@/lib/pdf/documents'

const WIDTH = 240

/** The first page, drawn once it scrolls into view. */
export function Thumbnail({ documentId }: { documentId: string }) {
  const host = useRef<HTMLSpanElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const seen = useInView(host, { once: true, margin: '200px' })
  const [text, setText] = useState<string | null>(null)
  const [drawn, setDrawn] = useState(false)

  useEffect(() => {
    if (!seen) return
    let cancelled = false
    void (async () => {
      const doc = await openDocument(client, documentId)
      if (cancelled) return
      if (doc.kind === 'text') setText(doc.pages[0]?.slice(0, 700) ?? '')
      else if (canvas.current) {
        const page = await doc.pdf.getPage(1)
        const viewport = page.getViewport({ scale: (WIDTH * 2) / page.getViewport({ scale: 1 }).width })
        // Drawn apart from the page, because one canvas can't take two drawings at once.
        const draft = document.createElement('canvas')
        draft.width = viewport.width
        draft.height = viewport.height
        await page.render({ canvas: draft, viewport }).promise
        if (cancelled || !canvas.current) return
        canvas.current.width = draft.width
        canvas.current.height = draft.height
        canvas.current.getContext('2d')!.drawImage(draft, 0, 0)
      }
      setDrawn(true)
    })().catch(() => {})
    return () => {
      cancelled = true
    }
  }, [seen, documentId])

  return (
    <span ref={host} className="thumb" data-drawn={drawn || undefined}>
      {text === null ? <canvas ref={canvas} aria-hidden="true" /> : <span className="thumb__text" aria-hidden="true">{text}</span>}
    </span>
  )
}
