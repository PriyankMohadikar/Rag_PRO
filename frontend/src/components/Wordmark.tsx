import { Link } from 'react-router'

/** An open book that is also an M, with one line highlighted along the fold. */
export function Wordmark() {
  return (
    <Link to="/" className="wordmark" aria-label="Memora, back to the start page">
      <svg width="28" height="28" viewBox="0 0 32 32" aria-hidden="true">
        <path d="M2 5.5a2.5 2.5 0 0 1 3.7-2.2L16 9l10.3-5.7A2.5 2.5 0 0 1 30 5.5V26a3 3 0 0 1-3 3h-3.5V13.5L16 17.7l-7.5-4.2V29H5a3 3 0 0 1-3-3Z" fill="currentColor" />
        <path d="M8.5 16.1 16 20.3l7.5-4.2v5.2L16 25.5l-7.5-4.2Z" fill="#ffe14d" />
      </svg>
      <span>Memora</span>
    </Link>
  )
}
