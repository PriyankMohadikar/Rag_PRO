import type { Passage } from './api/types'

export function ms(v: number): string {
  if (v < 0.1) return 'under 0.1 ms'
  return v < 10 ? `${v.toFixed(1)} ms` : v < 1000 ? `${Math.round(v)} ms` : `${(v / 1000).toFixed(1)} s`
}

export function fileSize(bytes: number): string {
  const mb = bytes / 1024 / 1024
  return mb < 0.1 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${mb < 10 ? mb.toFixed(1) : Math.round(mb)} MB`
}

export const percent = (v: number) => `${Math.round(v * 100)}%`

export const count = (n: number, one: string, many = `${one}s`) => `${n.toLocaleString()} ${n === 1 ? one : many}`

/** What to call a passage: its heading without the section number, or its first words if it has none. */
export function passageName({ headingPath, text }: Passage): string {
  const heading = (headingPath.at(-1) ?? '').replace(/^\d+(\.\d+)*\.?\s+/, '')
  return heading || `${text.split(' ', 7).join(' ')}…`
}
