import { motion } from 'motion/react'
import { useRef, useState } from 'react'
import { useMemora } from '@/app/store'
import { Icon } from '@/components/Icon'
import { client } from '@/lib/api/client'
import { settle } from '@/lib/motion'

/** Three sheets that fan out when a file is over them. */
const SHEETS = [
  { rest: { rotate: -5, x: -10, y: 5 }, open: { rotate: -15, x: -46, y: 4 } },
  { rest: { rotate: 4, x: 10, y: 3 }, open: { rotate: 13, x: 46, y: 2 } },
  { rest: { rotate: 0, x: 0, y: 0 }, open: { rotate: 0, x: 0, y: -12 } },
]

export function DropZone() {
  const limits = useMemora((s) => s.limits)
  const upload = useMemora((s) => s.upload)
  const input = useRef<HTMLInputElement>(null)
  const depth = useRef(0)
  const [over, setOver] = useState(false)
  const [hover, setHover] = useState(false)
  const kinds = client.accepts.map((e) => (e === '.docx' ? 'Word' : e.slice(1).toUpperCase()))
  // Nothing can be dropped with a finger.
  const [touch] = useState(() => matchMedia('(hover: none)').matches)
  const enter = (change: number) => {
    depth.current += change
    setOver(depth.current > 0)
  }

  return (
    <div
      className="drop" data-over={over || undefined}
      onDragEnter={() => enter(1)} onDragLeave={() => enter(-1)}
      // The shell takes the files, so that they can be dropped anywhere.
      onDrop={() => {
        depth.current = 0
        setOver(false)
      }}
      onPointerEnter={(e) => e.pointerType === 'mouse' && setHover(true)} onPointerLeave={() => setHover(false)}
    >
      <div className="drop__sheets" aria-hidden="true">
        {SHEETS.map((s, i) => (
          <motion.span key={i} initial={false} animate={over ? s.open : hover ? { ...s.open, rotate: s.open.rotate / 1.8, x: s.open.x / 1.8, y: s.open.y / 1.8 } : s.rest} transition={{ type: 'spring', duration: 0.5, bounce: 0.25 }}>
            {i === 2 && <Icon name="upload" size={30} />}
          </motion.span>
        ))}
      </div>
      <div className="drop__say">
        <motion.h2 key={over ? 'over' : 'rest'} initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={settle}>{over ? 'Let go to add them' : touch ? 'Add your files' : 'Drop your files here'}</motion.h2>
        <p className="quiet">
          {kinds.slice(0, -1).join(', ')} or {kinds.at(-1)}{limits && `, up to ${limits.maxUploadMb} MB and ${limits.maxPages} pages each`}. You can add several at once.
        </p>
        <button type="button" className="button" onClick={() => input.current?.click()}>Choose files</button>
        <input
          ref={input} type="file" multiple hidden accept={client.accepts.join(',')}
          onChange={(e) => {
            upload([...(e.target.files ?? [])])
            e.target.value = ''
          }}
        />
      </div>
      <p className="drop__private">
        <Icon name="lock" size={20} />
        {client.engine === 'demo'
          ? 'Your files stay in this browser tab. Nothing is uploaded.'
          : 'Only you can see what you add, and it is deleted after 24 hours. Free AI services from Google and others read it, so add nothing confidential.'}
      </p>
    </div>
  )
}
