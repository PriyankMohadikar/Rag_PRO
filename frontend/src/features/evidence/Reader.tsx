import { useEffect, useRef } from 'react'
import { useMemora, type OpenPage } from '@/app/store'
import { Icon } from '@/components/Icon'
import { DocumentPage } from './DocumentPage'

/** A document at full size, on top of whatever section you are in. On phones this is where quotes open. */
export function Reader() {
  const reader = useMemora((s) => s.reader)
  const openReader = useMemora((s) => s.openReader)
  const pages = useMemora((s) => s.documents.find((d) => d.id === s.reader?.documentId)?.pages ?? 1)
  const dialog = useRef<HTMLDialogElement>(null)
  // Stays on screen while the dialog closes.
  const last = useRef<OpenPage | null>(null)
  if (reader) last.current = reader
  const shown = reader ?? last.current

  useEffect(() => {
    if (reader && !dialog.current?.open) dialog.current?.showModal()
    if (!reader) dialog.current?.close()
  }, [reader])

  const turn = (page: number) => shown && page >= 1 && page <= pages && openReader({ ...shown, page })
  return (
    <dialog
      ref={dialog} className="reader" aria-label="Document"
      onClose={() => useMemora.getState().reader && openReader(null)}
      onClick={(e) => e.target === dialog.current && openReader(null)}
      onKeyDown={(e) => {
        if (e.key === 'ArrowLeft' && shown) turn(shown.page - 1)
        if (e.key === 'ArrowRight' && shown) turn(shown.page + 1)
      }}
    >
      {shown && (
        <DocumentPage open={shown} onTurn={turn}>
          <button type="button" className="icon-button" aria-label="Close" onClick={() => openReader(null)}><Icon name="close" /></button>
        </DocumentPage>
      )}
    </dialog>
  )
}
