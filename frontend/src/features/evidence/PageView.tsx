import { motion } from 'motion/react'
import type { RenderTask } from 'pdfjs-dist'
import { useEffect, useRef, useState } from 'react'
import type { MemoraClient } from '@/lib/api/types'
import { openDocument } from '@/lib/pdf/documents'
import { locate, type Box } from '@/lib/pdf/locate'
import { glide } from '@/lib/motion'
import { loadPdfjs } from '@/lib/pdf/pdf'
import './page.css'

export interface PageMark {
  n: number
  quote: string
}

interface Props {
  client: MemoraClient
  documentId: string
  page: number
  marks: PageMark[]
  activeMark: number | null
  label: string
  /** Called once the page is drawn and its marks are placed. */
  onPlaced?: () => void
}

export function PageView({ client, documentId, page, marks, activeMark, label, onPlaced }: Props) {
  const frame = useRef<HTMLDivElement>(null)
  const sheet = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  const [drawn, setDrawn] = useState<string | null>(null)
  const [failed, setFailed] = useState<string | null>(null)
  const [boxes, setBoxes] = useState<{ n: number; boxes: Box[] }[]>([])
  const key = `${documentId}/${page}/${width}`

  useEffect(() => {
    const el = frame.current
    if (!el) return
    let timer = 0
    const observer = new ResizeObserver(([entry]) => {
      const next = Math.floor(entry!.contentRect.width)
      clearTimeout(timer)
      timer = window.setTimeout(() => setWidth(next), 80)
    })
    setWidth(Math.floor(el.clientWidth))
    observer.observe(el)
    return () => {
      clearTimeout(timer)
      observer.disconnect()
    }
  }, [])

  useEffect(() => {
    if (!width || !sheet.current) return
    const host = sheet.current
    let cancelled = false
    let task: RenderTask | null = null
    setFailed(null)

    async function draw() {
      const doc = await openDocument(client, documentId)
      if (cancelled) return
      const next = document.createElement('div')
      if (doc.kind === 'text') {
        next.className = 'page__plain'
        next.textContent = doc.pages[page - 1] ?? ''
      } else {
        const pdfjs = await loadPdfjs()
        const pdfPage = await doc.pdf.getPage(page)
        const scale = width / pdfPage.getViewport({ scale: 1 }).width
        const viewport = pdfPage.getViewport({ scale })
        const ratio = Math.min(window.devicePixelRatio || 1, 2.5)
        const canvas = document.createElement('canvas')
        canvas.width = Math.floor(viewport.width * ratio)
        canvas.height = Math.floor(viewport.height * ratio)
        canvas.style.width = `${viewport.width}px`
        canvas.style.height = `${viewport.height}px`
        task = pdfPage.render({ canvas, viewport, transform: ratio === 1 ? undefined : [ratio, 0, 0, ratio, 0, 0] })
        await task.promise
        const text = document.createElement('div')
        text.className = 'page__text'
        text.style.setProperty('--total-scale-factor', String(scale))
        await new pdfjs.TextLayer({ textContentSource: pdfPage.streamTextContent(), container: text, viewport }).render()
        next.append(canvas, text)
      }
      // The old page stays up until the new one is ready, so turning pages never flashes.
      if (cancelled) return
      host.replaceChildren(next)
      setDrawn(key)
    }

    draw().catch((error: unknown) => {
      if (cancelled || (error as Error)?.name === 'RenderingCancelledException') return
      setFailed(error instanceof Error ? error.message : 'This page could not be drawn.')
    })
    return () => {
      cancelled = true
      task?.cancel()
    }
  }, [client, documentId, page, width, key])

  const current = drawn === key
  const lamp = current ? lampOver(boxes.find((b) => b.n === activeMark)?.boxes) : null
  const wanted = marks.map((m) => `${m.n}:${m.quote}`).join('|')
  useEffect(() => {
    if (!current || !sheet.current) return
    const root = sheet.current
    setBoxes(marks.map((m) => ({ n: m.n, boxes: locate(root, m.quote) })))
    // `wanted` stands in for `marks`, which is a new array on every render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [current, wanted, key])

  useEffect(() => {
    if (current) onPlaced?.()
  }, [boxes, current, onPlaced])

  return (
    <div className="page" ref={frame}>
      {failed && <p className="page__failed" role="alert">{failed}</p>}
      {/* Stays mounted after a failure, so the next page has somewhere to draw. */}
      <div className="page__sheet" role="document" aria-label={label} aria-busy={!current} hidden={Boolean(failed)}>
          <div ref={sheet} />
          {lamp && <Lamp {...lamp} />}
          {current &&
            boxes.map(({ n, boxes: lines }) => {
              // The thread ties on at the line that starts furthest left, so it stays off the text.
              const tie = lines.reduce((best, b, i) => (b.left < lines[best]!.left - 4 ? i : best), 0)
              return (
              <div key={n} data-mark={n} data-active={n === activeMark || undefined} className="page__mark">
                {lines.map((b, i) => (
                  <span
                    key={i}
                    data-passage={i === tie ? n : undefined}
                    style={{ left: b.left - 3, top: b.top - 1, width: b.width + 6, height: b.height + 2, animationDelay: `${i * 90}ms` }}
                  />
                ))}
              </div>
              )
            })}
      </div>
    </div>
  )
}

interface LampPosition {
  x: number
  y: number
  width: number
  height: number
}

/** Dims the page except around the quote, and travels when another quote is picked. */
function Lamp({ x, y, width, height }: LampPosition) {
  return (
    <motion.div
      className="page__lamp" aria-hidden="true" initial={{ opacity: 0, x, y: y - 70 }} animate={{ opacity: 1, x, y }} transition={{ ...glide, opacity: { duration: 0.35 } }}
      style={{ backgroundImage: `radial-gradient(ellipse ${width}px ${height}px at center, rgb(255 225 77 / 0.13), transparent 55%, var(--shade) 100%)` }}
    />
  )
}

function lampOver(lines: Box[] | undefined): LampPosition | null {
  if (!lines?.length) return null
  const left = Math.min(...lines.map((l) => l.left))
  const right = Math.max(...lines.map((l) => l.left + l.width))
  const top = Math.min(...lines.map((l) => l.top))
  const bottom = Math.max(...lines.map((l) => l.top + l.height))
  return { x: (left + right) / 2, y: (top + bottom) / 2, width: (right - left) * 0.75 + 110, height: (bottom - top) * 0.9 + 105 }
}
