import { motion } from 'motion/react'
import { activeTurn, useMemora } from '@/app/store'
import { Icon } from '@/components/Icon'
import { DocumentPage } from '@/features/evidence/DocumentPage'
import { settle } from '@/lib/motion'

/** The open page, with a tab for each quote of the current answer. */
export function Evidence() {
  const open = useMemora((s) => s.open)
  const documents = useMemora((s) => s.documents)
  const turn = useMemora(activeTurn)
  const active = useMemora((s) => s.activeCitation)
  const showCitation = useMemora((s) => s.showCitation)
  const openPage = useMemora((s) => s.openPage)
  const openReader = useMemora((s) => s.openReader)

  if (!open) return <p className="ask__nopage quiet">Add a document to see its pages here.</p>
  return (
    <>
      {turn && turn.citations.length > 1 && (
        <div className="quotes" role="group" aria-label="Quotes in this answer">
          {turn.citations.map((c) => (
            <button key={c.n} type="button" data-mark={c.n} aria-pressed={c.n === active} onClick={() => showCitation(turn.id, c)}>
              {c.n === active && <motion.span layoutId="quote" className="quotes__lit" transition={settle} />}
              <span className="tag">{c.n}</span>
              <span className="quotes__name">{documents.find((d) => d.id === c.documentId)?.name ?? 'Removed document'}</span>
              <span className="quiet">p. {c.page}</span>
            </button>
          ))}
        </div>
      )}
      <DocumentPage open={open} onTurn={(page) => openPage(open.documentId, page)}>
        <button type="button" className="button button--soft button--small" onClick={() => openReader(open)}><Icon name="documents" size={18} />Full size</button>
      </DocumentPage>
    </>
  )
}
