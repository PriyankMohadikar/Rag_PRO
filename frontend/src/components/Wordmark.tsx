import { Link } from 'react-router'

/** A page with one line lit: the whole product in one shape. */
export function Wordmark() {
  return (
    <Link to="/" className="wordmark" aria-label="Folio, back to the start page">
      <svg width="26" height="30" viewBox="0 0 26 30" aria-hidden="true">
        <path d="M3 1h14l8 8v17a3 3 0 0 1-3 3H3a2 2 0 0 1-2-2V3a2 2 0 0 1 2-2Z" fill="currentColor" />
        <path d="M6 10h8M6 22h13" stroke="var(--wordmark-line, var(--frame))" strokeWidth="2.400" strokeLinecap="round" />
        <rect x="1" y="13" width="24" height="6" fill="#ffe14d" />
      </svg>
      <span>Folio</span>
    </Link>
  )
}
