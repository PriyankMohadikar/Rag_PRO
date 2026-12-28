import { useEffect, useState, type RefObject } from 'react'
import './threads.css'

interface Thread {
  n: number
  path: string
  /** Where the thread touches the passage. Null when the passage is scrolled out of view. */
  end: { x: number; y: number } | null
}

interface Props {
  /** Holds both ends of every thread. Threads are drawn in its coordinates. */
  container: RefObject<HTMLElement | null>
  /** Prefix of the `data-anchor` attributes to connect, i.e. the turn's id. */
  source: string
  active: number | null
}

/**
 * Draws a line from each citation number to its passage on the open page.
 * Both ends are found in the DOM, so answer and page can scroll separately.
 */
export function Threads({ container, source, active }: Props) {
  const [threads, setThreads] = useState<Thread[]>([])

  useEffect(() => {
    const root = container.current
    if (!root) return
    let frame = 0
    let last = ''

    const measure = () => {
      frame = 0
      const origin = root.getBoundingClientRect()
      const next: Thread[] = []
      for (const anchor of root.querySelectorAll<HTMLElement>(`[data-anchor^="${CSS.escape(source)}:"]`)) {
        const n = Number(anchor.dataset.anchor!.split(':').at(-1))
        const passage = root.querySelector<HTMLElement>(`[data-passage="${n}"]`)
        if (!passage) continue
        const a = anchor.getBoundingClientRect()
        const p = passage.getBoundingClientRect()
        const y1 = a.top + a.height / 2
        if (!p.width || !a.width || p.left <= a.right || outside(y1, anchor)) continue
        const y = p.top + p.height / 2
        const bounds = scroller(passage)?.getBoundingClientRect()
        const hidden = bounds ? y < bounds.top || y > bounds.bottom : false
        const y2 = bounds ? Math.min(bounds.bottom, Math.max(bounds.top, y)) : y
        const from = { x: a.right - origin.left, y: y1 - origin.top }
        // A passage in the middle of a line gets its thread tied in the page margin instead of across the words before it.
        const sheet = passage.closest('.page__sheet')?.getBoundingClientRect()
        const margin = sheet ? sheet.left + sheet.width * 0.09 : p.left
        const x2 = sheet && p.left > sheet.left + sheet.width * 0.2 ? margin : p.left
        const to = { x: x2 - origin.left, y: y2 - origin.top }
        const bend = Math.max(24, (to.x - from.x) * 0.5)
        next.push({
          n,
          path: `M${r(from.x)} ${r(from.y)}C${r(from.x + bend)} ${r(from.y)} ${r(to.x - bend)} ${r(to.y)} ${r(to.x)} ${r(to.y)}`,
          end: hidden ? null : to,
        })
      }
      const signature = JSON.stringify(next)
      if (signature !== last) {
        last = signature
        setThreads(next)
      }
    }
    const schedule = () => {
      frame ||= requestAnimationFrame(measure)
    }

    schedule()
    const resize = new ResizeObserver(schedule)
    resize.observe(root)
    const mutation = new MutationObserver(schedule)
    mutation.observe(root, { childList: true, subtree: true, attributes: true, attributeFilter: ['data-anchor', 'data-passage'] })
    root.addEventListener('scroll', schedule, { capture: true, passive: true })
    window.addEventListener('scroll', schedule, { passive: true })
    return () => {
      cancelAnimationFrame(frame)
      resize.disconnect()
      mutation.disconnect()
      root.removeEventListener('scroll', schedule, { capture: true })
      window.removeEventListener('scroll', schedule)
    }
  }, [container, source])

  return (
    <svg className="threads" aria-hidden="true">
      {threads.map((t) => (
        <g key={`${source}:${t.n}`} data-mark={t.n} data-active={t.n === active || undefined}>
          <path d={t.path} pathLength={1} />
          {t.end && <circle cx={t.end.x} cy={t.end.y} r={4} />}
        </g>
      ))}
    </svg>
  )
}

function scroller(el: HTMLElement): HTMLElement | null {
  return el.closest<HTMLElement>('[data-scroller]')
}

function outside(y: number, el: HTMLElement): boolean {
  const bounds = scroller(el)?.getBoundingClientRect()
  return bounds ? y < bounds.top || y > bounds.bottom : false
}

const r = (v: number) => Math.round(v * 10) / 10
