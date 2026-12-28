import { useCallback, useEffect, useMemo, useRef, type ReactNode } from 'react'
import { activeTurn, useMemora, type OpenPage } from '@/app/store'
import { Icon } from '@/components/Icon'
import { client } from '@/lib/api/client'
import { PageView } from './PageView'
import './document-page.css'

interface Props {
  open: OpenPage
  onTurn: (page: number) => void
  /** Extra controls at the end of the bar. */
  children?: ReactNode
}

/** One page of a document, with the quotes of the current answer marked on it. */
export function DocumentPage({ open, onTurn, children }: Props) {
  const doc = useMemora((s) => s.documents.find((d) => d.id === open.documentId))
  const citations = useMemora((s) => activeTurn(s)?.citations)
  const activeCitation = useMemora((s) => s.activeCitation)
  const focusRequest = useMemora((s) => s.focusRequest)
  const scroller = useRef<HTMLDivElement>(null)
  const handled = useRef(0)
  const { documentId, page } = open

  const marks = useMemo(
    () => (citations ?? []).filter((c) => c.documentId === documentId && c.page === page).map(({ n, quote }) => ({ n, quote })),
    [citations, documentId, page],
  )

  // Bring the cited lines into view once per request, after the page has been drawn.
  const reveal = useCallback(() => {
    if (handled.current === focusRequest || !scroller.current) return
    const mark = scroller.current.querySelector<HTMLElement>(`[data-passage="${activeCitation}"]`)
    if (!mark) return
    handled.current = focusRequest
    const view = scroller.current.getBoundingClientRect()
    const at = mark.getBoundingClientRect()
    if (at.top < view.top + 40 || at.bottom > view.bottom - 60)
      scroller.current.scrollTo({ top: scroller.current.scrollTop + at.top - view.top - view.height * 0.35, behavior: 'smooth' })
  }, [activeCitation, focusRequest])
  useEffect(reveal, [reveal])

  const pages = doc?.pages ?? 1
  return (
    <div className="docpage">
      <header className="docpage__bar">
        <p className="docpage__name" title={doc?.name}>{doc?.name ?? 'Document'}</p>
        <div className="docpage__turn">
          <button type="button" className="icon-button" aria-label="Previous page" disabled={page <= 1} onClick={() => onTurn(page - 1)}><Icon name="back" size={20} /></button>
          <span className="num">{page} of {pages}</span>
          <button type="button" className="icon-button" aria-label="Next page" disabled={page >= pages} onClick={() => onTurn(page + 1)}><Icon name="next" size={20} /></button>
        </div>
        {children}
      </header>
      <div className="docpage__scroll" ref={scroller} data-scroller>
        <PageView
          client={client} documentId={documentId} page={page} marks={marks}
          activeMark={activeCitation} label={`${doc?.name ?? 'Document'}, page ${page}`} onPlaced={reveal}
        />
      </div>
    </div>
  )
}
