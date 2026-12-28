import { DemoClient } from './demoClient'
import { HttpClient } from './httpClient'
import type { MemoraClient } from './types'

const url = import.meta.env.VITE_API_URL as string | undefined

/** The one place that decides which engine the workspace talks to. */
export const client: MemoraClient = url ? new HttpClient(url.replace(/\/$/, '')) : new DemoClient()

export type { MemoraClient }
