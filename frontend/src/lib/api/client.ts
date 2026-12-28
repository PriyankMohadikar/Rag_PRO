import { DemoClient } from './demoClient'
import { HttpClient } from './httpClient'
import type { FolioClient } from './types'

const url = import.meta.env.VITE_API_URL as string | undefined

/** The one place that decides which engine the workspace talks to. */
export const client: FolioClient = url ? new HttpClient(url.replace(/\/$/, '')) : new DemoClient()

export type { FolioClient }
