import { motion } from 'motion/react'
import { useEffect, useRef, useState } from 'react'
import type { Candidate } from '@/lib/api/types'
import { passageName } from '@/lib/format'
import { easeOut } from '@/lib/motion'
import './rank.css'

const ROW = 52
const INSET = 12
/** The rest is behind a button. */
const FIRST = 8

interface Props {
  candidates: Candidate[]
  /** The demo compares wording; the backend compares meaning. */
  similarityLabel: string
  documentName: (id: string) => string
  selected?: string | null
  onPick?: (candidate: Candidate) => void
}

/** Each line is a passage. Follow it left to right to see how every step moved it. */
export function RankChart({ candidates: all, similarityLabel, documentName, selected, onPick }: Props) {
  const plot = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(240)
  const [hovered, setHovered] = useState<string | null>(null)
  const [showAll, setShowAll] = useState(false)
  const candidates = showAll ? all : all.slice(0, FIRST)

  useEffect(() => {
    const el = plot.current
    if (!el) return
    const observer = new ResizeObserver(([e]) => setWidth(e!.contentRect.width))
    observer.observe(el)
    return () => observer.disconnect()
  }, [])

  // Narrow screens have no room for four labels side by side, so every other one drops a row.
  const stagger = width < 230
  const TOP = stagger ? 46 : 30
  const lanes = ['Keywords', similarityLabel, 'Combined', 'Reranked']
  const x = (lane: number) => INSET + (lane * (width - INSET * 2)) / (lanes.length - 1)
  const y = (rank: number) => TOP + (rank - 0.5) * ROW
  const height = TOP + candidates.length * ROW

  return (
    <figure className="ranks">
      <div className="ranks__body">
        <div className="ranks__plot" ref={plot}>
          <svg width={width} height={height} role="img" aria-label="How each passage moved between search steps. The same data is in the table below.">
            {lanes.map((label, i) => (
              <g key={label}>
                <text x={x(i)} y={stagger && i % 2 ? 30 : 12} className="ranks__lane" textAnchor={i === 0 ? 'start' : i === lanes.length - 1 ? 'end' : 'middle'} dx={i === 0 ? -INSET : i === lanes.length - 1 ? INSET : 0}>
                  {label}
                </text>
                <line x1={x(i)} x2={x(i)} y1={TOP} y2={height} className="ranks__axis" />
              </g>
            ))}
            {[...candidates]
              .sort((a, b) => order(a, hovered) - order(b, hovered))
              .map((c) => {
                const points = [c.keywordRank, c.similarityRank, c.fusedRank, c.rerankRank]
                  .map((rank, lane) => (rank ? { x: x(lane), y: y(Math.min(rank, candidates.length + 0.8)), below: rank > candidates.length } : null))
                  .filter((p) => p !== null)
                return (
                  <g
                    key={c.passage.id}
                    className="ranks__line"
                    data-mark={c.citation ?? undefined}
                    data-hover={hovered === c.passage.id || undefined}
                    onPointerEnter={() => setHovered(c.passage.id)}
                    onPointerLeave={() => setHovered(null)}
                  >
                    <path d={smooth(points)} className="ranks__hit" />
                    {/* Drawn left to right, in the order the steps happened. */}
                    <motion.path
                      d={smooth(points)} className="ranks__path"
                      initial={{ pathLength: 0 }} whileInView={{ pathLength: 1 }} viewport={{ once: true }}
                      transition={{ duration: 0.9, ease: easeOut, delay: (c.rerankRank - 1) * 0.045 }}
                    />
                    {/* A line from below the chart comes from a passage's lower place in that step. */}
                    {points.filter((p) => !p.below).map((p) => (
                      <circle key={p.x} cx={p.x} cy={p.y} r={c.citation ? 5.5 : 4} />
                    ))}
                  </g>
                )
              })}
          </svg>
        </div>
        <ol className="ranks__labels" style={{ paddingTop: TOP }}>
          {candidates.map((c) => (
            <li key={c.passage.id} style={{ height: ROW }} data-mark={c.citation ?? undefined} data-hover={hovered === c.passage.id || undefined} data-selected={selected === c.passage.id || undefined}>
              <button
                type="button" aria-pressed={onPick ? selected === c.passage.id : undefined}
                disabled={!onPick}
                onClick={() => onPick?.(c)}
                onPointerEnter={() => setHovered(c.passage.id)}
                onPointerLeave={() => setHovered(null)}
                onFocus={() => setHovered(c.passage.id)}
                onBlur={() => setHovered(null)}
              >
                <span className="ranks__title">
                  {c.citation && <b className="tag">{c.citation}</b>}
                  <span>{passageName(c.passage)}</span>
                </span>
                <span className="ranks__meta">
                  Page {c.passage.page}, score {c.rerankScore.toFixed(2)}, {documentName(c.passage.documentId)}
                </span>
              </button>
            </li>
          ))}
        </ol>
      </div>
      {all.length > FIRST && (
        <button type="button" className="button button--soft button--small ranks__more" onClick={() => setShowAll(!showAll)}>
          {showAll ? `Show the first ${FIRST}` : `Show all ${all.length}`}
        </button>
      )}
      <details className="ranks__table">
        <summary className="link">Show as a table</summary>
        <div>
          <table>
            <thead>
              <tr>
                <th scope="col">Passage</th>
                {lanes.map((l) => <th key={l} scope="col">{l}</th>)}
                <th scope="col">Score</th>
              </tr>
            </thead>
            <tbody>
              {candidates.map((c) => (
                <tr key={c.passage.id}>
                  <th scope="row">{passageName(c.passage)}</th>
                  {[c.keywordRank, c.similarityRank, c.fusedRank, c.rerankRank].map((rank, i) => <td key={i}>{rank ?? 'not found'}</td>)}
                  <td>{c.rerankScore.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </figure>
  )
}

/** SVG has no z-index, so the lines that matter are painted last. */
const order = (c: Candidate, hovered: string | null) => (c.passage.id === hovered ? 2 : c.citation ? 1 : 0)

function smooth(points: { x: number; y: number }[]): string {
  return points
    .map((p, i) => {
      const prev = points[i - 1]
      if (!prev) return `M${p.x} ${p.y}`
      const mid = (prev.x + p.x) / 2
      return `C${mid} ${prev.y} ${mid} ${p.y} ${p.x} ${p.y}`
    })
    .join('')
}
