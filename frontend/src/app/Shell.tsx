import { AnimatePresence, motion } from 'motion/react'
import { Suspense, useEffect, useRef, useState, type DragEvent } from 'react'
import { NavLink, useLocation, useNavigate, useOutlet } from 'react-router'
import { Icon, type IconName } from '@/components/Icon'
import { ThemeToggle } from '@/components/ThemeToggle'
import { Wordmark } from '@/components/Wordmark'
import { Reader } from '@/features/evidence/Reader'
import { settle } from '@/lib/motion'
import { isWorking, useMemora } from './store'
import './shell.css'

const SECTIONS: { path: string; label: string; icon: IconName }[] = [
  { path: '/ask', label: 'Ask', icon: 'ask' },
  { path: '/documents', label: 'Documents', icon: 'documents' },
  { path: '/how-it-works', label: 'How it works', icon: 'how' },
  { path: '/x-ray', label: 'X-ray', icon: 'xray' },
]

export default function Shell() {
  const { pathname } = useLocation()
  const outlet = useOutlet()
  const navigate = useNavigate()
  const loadLibrary = useMemora((s) => s.loadLibrary)
  const upload = useMemora((s) => s.upload)
  const reading = useMemora((s) => s.documents.filter(isWorking).length)
  const depth = useRef(0)
  const [dropping, setDropping] = useState(false)

  useEffect(() => {
    if (useMemora.getState().libraryState !== 'ready') void loadLibrary()
  }, [loadLibrary])
  useEffect(() => {
    document.title = `${SECTIONS.find((s) => s.path === pathname)?.label ?? 'Memora'}, Memora`
  }, [pathname])

  const drag = (change: number) => (e: DragEvent) => {
    if (!e.dataTransfer.types.includes('Files')) return
    e.preventDefault()
    depth.current += change
    setDropping(depth.current > 0)
  }

  return (
    <div
      className="shell"
      onDragEnter={drag(1)} onDragLeave={drag(-1)}
      onDragOver={(e) => e.dataTransfer.types.includes('Files') && e.preventDefault()}
      onDrop={(e) => {
        if (!e.dataTransfer.files.length) return
        e.preventDefault()
        depth.current = 0
        setDropping(false)
        upload([...e.dataTransfer.files])
        void navigate('/documents')
      }}
    >
      <div className="shell__rail">
        <Wordmark />
        <nav aria-label="Sections">
          {SECTIONS.map((s) => (
            <NavLink key={s.path} to={s.path} className="shell__tab">
              {({ isActive }) => (
                <>
                  <span className="shell__icon">
                    {isActive && <motion.span layoutId="tab" className="shell__lit" transition={settle} />}
                    <Icon name={s.icon} size={23} />
                    {s.icon === 'documents' && reading > 0 && <b className="shell__badge num" aria-label={`${reading} being added`}>{reading}</b>}
                  </span>
                  <span>{s.label}</span>
                </>
              )}
            </NavLink>
          ))}
        </nav>
        <ThemeToggle className="shell__theme" />
      </div>

      <main className="shell__sheet">
        <AnimatePresence mode="popLayout" initial={false}>
          <motion.div key={pathname} className="shell__view" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0, transition: { duration: 0.1 } }}>
            <Suspense fallback={null}>{outlet}</Suspense>
          </motion.div>
        </AnimatePresence>
        <AnimatePresence>
          {dropping && pathname !== '/documents' && (
            <motion.div className="shell__drop" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
              <motion.p initial={{ scale: 0.95 }} animate={{ scale: 1 }} transition={settle}><Icon name="upload" size={28} />Drop to add to your documents</motion.p>
            </motion.div>
          )}
        </AnimatePresence>
      </main>
      <Reader />
    </div>
  )
}
