import { AnimatePresence, motion } from 'motion/react'
import { useMemora } from '@/app/store'
import { client } from '@/lib/api/client'
import { DocumentCard } from './DocumentCard'
import { DropZone } from './DropZone'
import './documents.css'

export default function DocumentsView() {
  const documents = useMemora((s) => s.documents)
  const state = useMemora((s) => s.libraryState)
  const limits = useMemora((s) => s.limits)
  const loadLibrary = useMemora((s) => s.loadLibrary)
  const yours = documents.filter((d) => d.origin === 'yours')
  const samples = documents.filter((d) => d.origin === 'library')

  return (
    <div className="view">
      <div className="view__in">
        <h1 className="view__title">Documents</h1>
        <p className="view__lede">Every question is answered from these, and nothing else.</p>
        <DropZone />

        {state === 'waking' && <p className="shelf__waking quiet" role="status">The server is waking up. Your documents appear here in about a minute.</p>}
        {state === 'failed' && (
          <div className="shelf__problem" role="alert">
            <p>Your documents didn’t load.</p>
            <button type="button" className="button button--small" onClick={() => void loadLibrary()}>Load them again</button>
          </div>
        )}

        <AnimatePresence initial={false}>
          {yours.length > 0 && (
            <motion.section key="yours" className="shelf" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
              <h2>Yours{limits && <span className="quiet num">{yours.filter((d) => d.status !== 'failed').length} of {limits.maxDocuments}</span>}</h2>
              <ul>
                <AnimatePresence mode="popLayout" initial={false}>
                  {yours.map((d) => <DocumentCard key={d.key ?? d.id} doc={d} />)}
                </AnimatePresence>
              </ul>
            </motion.section>
          )}
        </AnimatePresence>
        {samples.length > 0 && (
          <section className="shelf">
            <h2>Samples</h2>
            <p className="quiet">Made-up documents from a made-up company{client.engine === 'server' ? ', shared by everyone who visits' : ''}.</p>
            <ul>{samples.map((d) => <DocumentCard key={d.id} doc={d} />)}</ul>
          </section>
        )}
      </div>
    </div>
  )
}
