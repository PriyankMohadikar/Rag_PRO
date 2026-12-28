/**
 * The contract between the workspace UI and whatever answers questions.
 * The in-browser demo engine implements it today; the FastAPI backend
 * (Phases 1 and 2) must return the same shapes.
 */

/** "waiting" and "uploading" only exist in the browser, before the server knows about the file. */
export type DocumentStatus = 'waiting' | 'uploading' | 'queued' | 'reading' | 'ready' | 'failed'

export interface LibraryDocument {
  id: string
  name: string
  fileType: 'pdf' | 'docx' | 'txt' | 'md'
  /** Shared demo library, or uploaded by this visitor. */
  origin: 'library' | 'yours'
  sizeBytes: number
  pages: number
  /** Drives the page-by-page progress while status is "reading". */
  pagesRead: number
  status: DocumentStatus
  /** Stays the same when the server replaces the browser's temporary id. */
  key?: string
  /** 0 to 1, while status is "uploading". */
  uploaded?: number
  /** What went wrong and what to do about it. Set when status is "failed". */
  error?: string
}

export interface Passage {
  id: string
  documentId: string
  page: number
  headingPath: string[]
  text: string
}

export interface Citation {
  /** 1-based, in order of appearance in the answer. */
  n: number
  passageId: string
  documentId: string
  page: number
  headingPath: string[]
  /** Exact text to find and highlight on the page. */
  quote: string
}

export interface AnswerSegment {
  text: string
  /** Citation number that supports this sentence, if any. */
  citation: number | null
}

export type AnswerKind = 'answer' | 'not-found' | 'clarify'

export interface Candidate {
  passage: Passage
  keywordRank: number | null
  similarityRank: number | null
  fusedRank: number
  rerankRank: number
  rerankScore: number
  /** Citation number, when the answer used this passage. */
  citation: number | null
}

export type StageId = 'rewrite' | 'cache' | 'search' | 'rerank' | 'answer'

export interface CacheDecision {
  /** "rejected": a similar question existed, but it pointed at different evidence. */
  outcome: 'exact' | 'similar' | 'rejected' | 'miss' | 'skipped'
  nearestQuestion?: string
  similarity?: number
  threshold: number
}

export interface Trace {
  engine: 'demo' | 'server'
  question: string
  standaloneQuestion: string
  rewritten: boolean
  cache: CacheDecision
  candidates: Candidate[]
  passagesSearched: number
  stages: { id: StageId; ms: number }[]
  llmCalls: number
  tokens: number
}

export interface Answer {
  id: string
  kind: AnswerKind
  segments: AnswerSegment[]
  citations: Citation[]
  trace: Trace
}

export type AnswerEvent =
  | { type: 'stage'; stage: StageId }
  | { type: 'segment'; index: number; text: string; citation: Citation | null }
  | { type: 'done'; answer: Answer }
  /** Ends the stream. Clients throw it, so the workspace never sees one. */
  | { type: 'error'; detail: string }

export interface AskOptions {
  question: string
  /** Standalone questions already asked, oldest first. */
  history: string[]
  skipCache?: boolean
  signal?: AbortSignal
}

/** What the evidence viewer needs to draw a document. */
export type DocumentSource =
  | { kind: 'pdf'; data: ArrayBuffer }
  /** Fetched a piece at a time, so one page of a large file opens quickly. */
  | { kind: 'pdf'; url: string; headers: Record<string, string> }
  | { kind: 'text'; pages: string[] }

export interface Limits {
  maxUploadMb: number
  maxPages: number
  /** How many documents of their own a visitor can have at a time. */
  maxDocuments: number
  /** The language model that writes the answers. Null in the demo, which only quotes. */
  answerModel: string | null
}

export interface MemoraClient {
  engine: 'demo' | 'server'
  /** File extensions the upload box accepts, with the dot. */
  accepts: string[]
  getLimits(): Promise<Limits>
  listDocuments(): Promise<LibraryDocument[]>
  /** Reports the document each time it changes. Aborting stops the transfer. */
  upload(file: File, onChange: (doc: Partial<LibraryDocument>) => void, signal: AbortSignal): Promise<void>
  removeDocument(id: string): Promise<void>
  getSource(id: string): Promise<DocumentSource>
  ask(options: AskOptions): AsyncIterable<AnswerEvent>
}
