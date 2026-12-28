import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { useMemora } from '@/app/store'
import { ThemeToggle } from '@/components/ThemeToggle'
import { Wordmark } from '@/components/Wordmark'
import { client } from '@/lib/api/client'
import { loadExamples, type Examples } from '@/lib/example'
import { Film } from './Film'
import { Hero } from './Hero'
import { Lookalikes } from './Lookalikes'
import { Statement } from './Statement'
import './landing.css'

export default function Landing() {
  const [shown, setShown] = useState<Examples | null>(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    document.title = 'Memora: answers with the page they came from'
    if (useMemora.getState().libraryState !== 'ready') void useMemora.getState().loadLibrary()
    loadExamples().then(setShown, () => setFailed(true))
  }, [])
  const nameOf = (id: string) => shown?.documents.find((d) => d.id === id)?.name ?? ''

  return (
    <div className="landing">
      <header className="landing__top">
        <Wordmark />
        <nav aria-label="Main">
          <Link to="/how-it-works">How it works</Link>
          <ThemeToggle className="landing__theme" />
        </nav>
      </header>
      <main>
        <Hero shown={shown} failed={failed} nameOf={nameOf} />
        <div className="landing__sheet">
          <Statement />
          <Film shown={shown} nameOf={nameOf} />
          <Lookalikes shown={shown} />
          <section className="closing">
            <h2>Now ask your own.</h2>
            <div className="closing__row">
              <p>
                {client.engine === 'demo'
                  ? 'This demo runs entirely in your browser, so a file you add never leaves the tab. It quotes your documents word for word.'
                  : 'The examples on this page run in your browser on sample documents. Inside, a language model writes the answers, and every one still points to the exact lines it came from.'}
              </p>
              <div className="closing__go">
                <Link to="/ask" className="button">Ask a question</Link>
                <Link to="/documents" className="button button--soft">Add documents</Link>
              </div>
            </div>
          </section>
        </div>
      </main>
    </div>
  )
}
