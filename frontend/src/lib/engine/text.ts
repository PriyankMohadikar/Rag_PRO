/** Small text toolkit shared by the demo engine's search, rerank and cache. */

const STOPWORDS = new Set(
  `a an and are as at be been but by can could did do does for from get gets give given had has have how i if in into is it its
  may me must my need of on or our should so than that the their them then there these they this to too us was we were what when
  where which who why will with would you your much many long please tell about any am go goes happen happens company`.split(/\s+/),
)

/**
 * A few everyday synonyms, so the demo copes with wording that isn't in the
 * documents. The real backend gets this from embeddings.
 */
const SYNONYMS: Record<string, string> = {
  holiday: 'leave', vacation: 'leave', pto: 'leave', ill: 'sick', illness: 'sick', sickness: 'sick',
  quit: 'notice', resign: 'notice', maternity: 'parental', paternity: 'parental', baby: 'parental',
  wfh: 'remote', home: 'remote', food: 'meal', lunch: 'meal', dinner: 'meal', mileage: 'kilometre',
  km: 'kilometre', plane: 'flight', fly: 'flight', reimburse: 'claim', refund: 'claim', guarantee: 'warranty',
  recharge: 'charge', deep: 'depth', lose: 'lost', cold: 'freezing', wash: 'clean', rinse: 'clean', course: 'training', calibrated: 'calibrate', calibration: 'calibrate',
}

export function stem(word: string): string {
  let w = word
  if (w.length > 4 && w.endsWith('ies')) w = `${w.slice(0, -3)}y`
  else if (w.length > 5 && /(ches|shes|sses|xes)$/.test(w)) w = w.slice(0, -2)
  else if (w.length > 3 && w.endsWith('s') && !/(ss|us|is)$/.test(w)) w = w.slice(0, -1)
  if (w.length > 6 && w.endsWith('ing')) w = w.slice(0, -3)
  else if (w.length > 5 && w.endsWith('ed')) w = w.slice(0, -2)
  if (w.length > 4 && w.endsWith('e')) w = w.slice(0, -1)
  return w
}

const STEMMED_SYNONYMS = new Map(Object.entries(SYNONYMS).map(([from, to]) => [stem(from), stem(to)]))

export function terms(text: string): string[] {
  return (text.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? [])
    .filter((w) => !STOPWORDS.has(w))
    .map((w) => STEMMED_SYNONYMS.get(stem(w)) ?? stem(w))
}

export function sentences(text: string): string[] {
  return text
    .split(/(?<=[.!?])\s+(?=[\p{Lu}\p{N}"'])/u)
    .map((s) => s.trim())
    .filter(Boolean)
}

export function normaliseQuestion(q: string): string {
  return q.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim()
}

export type Vector = Map<string, number>

/** Words plus character trigrams, so near-miss spellings still land close together. */
export function vectorise(text: string, idf: (term: string) => number): Vector {
  const v: Vector = new Map()
  const add = (key: string, weight: number) => v.set(key, (v.get(key) ?? 0) + weight)
  for (const t of terms(text)) {
    const weight = idf(t)
    add(t, weight)
    const padded = `^${t}$`
    for (let i = 0; i + 3 <= padded.length; i++) add(`#${padded.slice(i, i + 3)}`, weight * 0.25)
  }
  return v
}

export function cosine(a: Vector, b: Vector): number {
  let dot = 0
  let aa = 0
  let bb = 0
  for (const [k, x] of a) {
    aa += x * x
    const y = b.get(k)
    if (y) dot += x * y
  }
  for (const y of b.values()) bb += y * y
  return aa && bb ? dot / Math.sqrt(aa * bb) : 0
}
