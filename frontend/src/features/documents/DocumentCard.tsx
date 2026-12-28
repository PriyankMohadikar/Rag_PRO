import { AnimatePresence, motion } from 'motion/react'
import { forwardRef } from 'react'
import { isWorking, useMemora } from '@/app/store'
import { Icon } from '@/components/Icon'
import type { LibraryDocument } from '@/lib/api/types'
import { count, fileSize, percent } from '@/lib/format'
import { settle } from '@/lib/motion'
import { Thumbnail } from './Thumbnail'

export const DocumentCard = forwardRef<HTMLLIElement, { doc: LibraryDocument }>(function DocumentCard({ doc }, ref) {
  const openReader = useMemora((s) => s.openReader)
  const remove = useMemora((s) => s.removeDocument)
  const working = isWorking(doc)
  const ready = doc.status === 'ready'

  return (
    <motion.li ref={ref} layout="position" className="doc" data-status={doc.status} initial={{ opacity: 0, scale: 0.95 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.95, transition: { duration: 0.15 } }} transition={settle}>
      <button type="button" className="doc__open" disabled={!ready} aria-label={`Open ${doc.name}`} onClick={() => openReader({ documentId: doc.id, page: 1 })}>
        <span className="doc__stack" data-pages={Math.min(3, doc.pages || 1)}>
          <AnimatePresence initial={false} mode="popLayout">
            {ready ? (
              <motion.span key="page" className="doc__page" initial={{ opacity: 0 }} animate={{ opacity: 1 }}><Thumbnail documentId={doc.id} /></motion.span>
            ) : (
              <motion.span key="blank" className="doc__page doc__page--blank" exit={{ opacity: 0 }} data-working={working || undefined}>
                <i style={{ transform: `translateY(${progress(doc) * 100 - 100}%)` }} />
              </motion.span>
            )}
          </AnimatePresence>
        </span>
      </button>
      <div className="doc__about">
        <h3 title={doc.name}>{doc.name}</h3>
        {doc.status === 'failed' ? (
          <p className="doc__error" role="alert">{doc.error}</p>
        ) : (
          <p className={working ? 'quiet num' : 'quiet'} role={working ? 'status' : undefined}>{describe(doc)}</p>
        )}
      </div>
      {doc.origin === 'yours' && (
        <button type="button" className="icon-button doc__remove" onClick={() => void remove(doc.id)} aria-label={working ? `Cancel ${doc.name}` : `Remove ${doc.name}`} title={working ? 'Cancel' : 'Remove'}>
          <Icon name={working ? 'close' : 'trash'} size={20} />
        </button>
      )}
    </motion.li>
  )
})

/** Sending the file is the first third of the work, reading it is the rest. */
function progress(doc: LibraryDocument): number {
  if (doc.status === 'uploading') return (doc.uploaded ?? 0) / 3
  if (doc.status === 'queued') return 1 / 3
  if (doc.status === 'reading') return 1 / 3 + (doc.pages ? (doc.pagesRead / doc.pages) * (2 / 3) : 0)
  return 0
}

function describe(doc: LibraryDocument): string {
  switch (doc.status) {
    case 'waiting':
      return 'Waiting for the file before it'
    case 'uploading':
      return (doc.uploaded ?? 0) < 1 ? `Uploading, ${percent(doc.uploaded ?? 0)} of ${fileSize(doc.sizeBytes)}` : 'Uploaded, opening it'
    case 'queued':
      return 'Opening it'
    case 'reading':
      return doc.pages ? `Reading page ${Math.min(doc.pagesRead + 1, doc.pages)} of ${doc.pages}` : 'Reading'
    default:
      return `${count(doc.pages, 'page')}, ${fileSize(doc.sizeBytes)}`
  }
}
