import { terms } from './text'

const POINTS_BACK = /\b(it|its|they|them|their|that|those|this|these)\b/i
const WHAT_ABOUT = /^(?:and\s+)?(?:what|how)\s+about\s+(.+?)\??$|^and\s+(.+?)\??$/i
const PREPOSITION = '(?:during|after|before|for|in|on|with|without|by|under|over)'

export type Rewrite =
  | { kind: 'ok'; question: string; rewritten: boolean }
  | { kind: 'clarify'; word: string }

/**
 * Turns a follow-up into a question that stands on its own, so retrieval sees
 * the whole topic. Deterministic: small models are bad at deciding this.
 */
export function rewrite(question: string, previous: string | undefined): Rewrite {
  const q = question.trim()
  const about = q.match(WHAT_ABOUT)
  const fragment = about?.[1] ?? about?.[2]
  const pointer = q.match(POINTS_BACK)?.[1]
  const vague = Boolean(pointer) && terms(q).length <= 3

  if (!previous) {
    return vague && pointer ? { kind: 'clarify', word: pointer.toLowerCase() } : { kind: 'ok', question: q, rewritten: false }
  }

  if (fragment) {
    // "What about after probation?" swaps out "during probation" in the previous question.
    const parts = fragment.match(new RegExp(`^(${PREPOSITION})\\s+(.+)$`, 'i'))
    if (parts?.[2]) {
      const swap = new RegExp(`\\b${PREPOSITION}\\s+(?:my\\s+|the\\s+|a\\s+)?${escape(parts[2].replace(/^(my|the|a)\s+/i, ''))}\\b`, 'i')
      if (swap.test(previous)) return { kind: 'ok', question: previous.replace(swap, fragment), rewritten: true }
    }
    return { kind: 'ok', question: `${previous.replace(/\?+$/, '')}, ${fragment}?`, rewritten: true }
  }

  if (vague) {
    return { kind: 'ok', question: `${q.replace(/\?+$/, '')} (${previous.replace(/\?+$/, '')})?`, rewritten: true }
  }
  return { kind: 'ok', question: q, rewritten: false }
}

const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
