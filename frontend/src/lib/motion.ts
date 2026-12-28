import type { Transition } from 'motion/react'

/** One timing family for the whole app. CSS uses the same curves from styles/tokens.css. */
export const easeOut = [0.23, 1, 0.32, 1] as const

export const quick: Transition = { duration: 0.18, ease: easeOut }
export const settle: Transition = { type: 'spring', duration: 0.45, bounce: 0.12 }
/** For the lamp and other things that travel across a page. */
export const glide: Transition = { type: 'spring', duration: 0.75, bounce: 0.08 }
