import { readEvents } from './sse'
import type { AnswerEvent, AskOptions, DocumentSource, MemoraClient, LibraryDocument, Limits } from './types'

const POLL_MS = 800
/** The server looks at the last few at most. */
const RECENT_QUESTIONS = 10

/** Talks to the FastAPI backend. Endpoints are listed in docs/API_CONTRACT.md. */
export class HttpClient implements MemoraClient {
  readonly engine = 'server' as const
  readonly accepts = ['.pdf', '.docx', '.txt', '.md']
  private readonly fileTypes = new Map<string, LibraryDocument['fileType']>()

  constructor(private readonly baseUrl: string) {}

  private async request(path: string, init: RequestInit = {}): Promise<Response> {
    const response = await fetch(`${this.baseUrl}${path}`, { ...init, headers: { 'X-Session-Id': sessionId(), ...init.headers } })
    if (response.ok) return response
    throw problem(response.status, await response.json().catch(() => null))
  }

  async getLimits(): Promise<Limits> {
    return (await this.request('/config')).json()
  }

  async listDocuments(): Promise<LibraryDocument[]> {
    const documents: LibraryDocument[] = await (await this.request('/documents')).json()
    for (const d of documents) this.fileTypes.set(d.id, d.fileType)
    return documents
  }

  async upload(file: File, onChange: (doc: Partial<LibraryDocument>) => void, signal: AbortSignal) {
    let doc = await this.send(file, (uploaded) => onChange({ status: 'uploading', uploaded }), signal)
    this.fileTypes.set(doc.id, doc.fileType)
    onChange(doc)
    while (doc.status === 'queued' || doc.status === 'reading') {
      await new Promise((r) => setTimeout(r, POLL_MS))
      if (signal.aborted) return
      doc = await (await this.request(`/documents/${doc.id}`)).json()
      onChange(doc)
    }
  }

  /** fetch can't report how much of a file has been sent, so this one uses XMLHttpRequest. */
  private send(file: File, onProgress: (uploaded: number) => void, signal: AbortSignal): Promise<LibraryDocument> {
    return new Promise((resolve, reject) => {
      const body = new FormData()
      body.append('file', file)
      const xhr = new XMLHttpRequest()
      xhr.open('POST', `${this.baseUrl}/documents`)
      xhr.setRequestHeader('X-Session-Id', sessionId())
      xhr.responseType = 'json'
      xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total)
      xhr.onload = () => (xhr.status < 300 ? resolve(xhr.response as LibraryDocument) : reject(problem(xhr.status, xhr.response)))
      xhr.onerror = () => reject(new Error('The upload was interrupted. Check your connection and add the file again.'))
      xhr.onabort = () => reject(new DOMException('Upload cancelled', 'AbortError'))
      signal.addEventListener('abort', () => xhr.abort(), { once: true })
      xhr.send(body)
    })
  }

  async removeDocument(id: string) {
    await this.request(`/documents/${id}`, { method: 'DELETE' })
  }

  async getSource(id: string): Promise<DocumentSource> {
    if (this.fileTypes.get(id) === 'pdf') return { kind: 'pdf', url: `${this.baseUrl}/documents/${id}/source`, headers: { 'X-Session-Id': sessionId() } }
    return { kind: 'text', pages: ((await (await this.request(`/documents/${id}/source`)).json()) as { pages: string[] }).pages }
  }

  async *ask({ signal, history, ...rest }: AskOptions): AsyncGenerator<AnswerEvent> {
    const body = { ...rest, history: history.slice(-RECENT_QUESTIONS) }
    const response = await this.request('/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
      body: JSON.stringify(body),
      signal,
    })
    if (!response.body) throw new Error('The server sent an empty answer.')
    for await (const event of readEvents<AnswerEvent>(response.body)) {
      // By now the response has started, so a failure can't be an HTTP status any more.
      if (event.type === 'error') throw new Error(event.detail)
      yield event
    }
  }
}

/** The server explains itself in `detail`, which is written for the visitor. */
function problem(status: number, body: { detail?: unknown } | null): Error {
  if (typeof body?.detail === 'string') return new Error(body.detail)
  return new Error(status === 429 ? 'Too many requests. Try again in a few minutes.' : `The server answered with an error (${status}).`)
}

function sessionId(): string {
  // The app's first name. Renaming the key would cut visitors off from what they uploaded.
  const key = 'folio-session'
  let id = localStorage.getItem(key)
  if (!id) {
    id = crypto.randomUUID()
    localStorage.setItem(key, id)
  }
  return id
}
