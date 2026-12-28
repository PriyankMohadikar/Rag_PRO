import { create } from 'zustand'
import { client } from '@/lib/api/client'
import type { Answer, Citation, LibraryDocument, Limits, StageId } from '@/lib/api/types'
import { closeDocument } from '@/lib/pdf/documents'

export interface Turn {
  id: string
  question: string
  status: 'working' | 'done' | 'failed'
  stage: StageId | null
  segments: { text: string; citation: Citation | null }[]
  /** Grows while the answer is written, so its page can open before the last word. */
  citations: Citation[]
  answer: Answer | null
  error?: string
}

export interface OpenPage {
  documentId: string
  page: number
}

interface MemoraState {
  documents: LibraryDocument[]
  /** `waking` once loading takes so long that a free server must have been asleep. */
  libraryState: 'loading' | 'waking' | 'ready' | 'failed'
  limits: Limits | null
  turns: Turn[]
  /** The answer whose evidence is on the desk. */
  activeTurnId: string | null
  activeCitation: number | null
  /** Goes up whenever a citation is picked, so the viewer scrolls to it even if it was already active. */
  focusRequest: number
  /** The page beside the conversation. */
  open: OpenPage | null
  /** The page in the full-size reader, on top of everything. */
  reader: OpenPage | null

  loadLibrary(): Promise<void>
  upload(files: Iterable<File>): void
  removeDocument(id: string): Promise<void>
  ask(question: string, options?: { skipCache?: boolean }): Promise<void>
  selectTurn(turnId: string): void
  showCitation(turnId: string, citation: Citation): void
  openPage(documentId: string, page: number): void
  openReader(page: OpenPage | null): void
}

const FOLLOW_MS = 2000
const WAKING_AFTER_MS = 4000
/** A server that is starting can refuse the first requests. It takes about a minute. */
const RETRY_MS = 5000
const KEEP_TRYING_MS = 150_000

let loading: Promise<void> | null = null

/** Large files go up one after the other, so each one's progress keeps moving. */
let uploads: Promise<void> = Promise.resolve()
const cancels = new Map<string, AbortController>()

export const useMemora = create<MemoraState>((set, get) => {
  const patchTurn = (id: string, change: Partial<Turn>) =>
    set((s) => ({ turns: s.turns.map((t) => (t.id === id ? { ...t, ...change } : t)) }))

  const current = (id: string) => get().turns.find((t) => t.id === id)?.citations ?? []

  /** Keeps the same array when nothing changed, so the open page isn't redrawn for every word. */
  const cite = (id: string, citations: Citation[]) => {
    const before = current(id)
    const key = (list: Citation[]) => list.map((c) => `${c.n}:${c.passageId}:${c.quote}`).join('|')
    if (key(before) === key(citations)) return
    patchTurn(id, { citations })
    const first = citations[0]
    if (first && key(before.slice(0, 1)) !== key([first]) && get().activeTurnId === id)
      set((s) => ({ activeCitation: first.n, open: { documentId: first.documentId, page: first.page }, focusRequest: s.focusRequest + 1 }))
  }

  /** After a reload, documents the server is still reading have nobody watching them. */
  const follow = async () => {
    if (!get().documents.some((d) => isWorking(d) && !cancels.has(d.id))) return
    await new Promise((r) => setTimeout(r, FOLLOW_MS))
    const fresh = await client.listDocuments().catch(() => [])
    set((s) => ({ documents: s.documents.map((d) => (cancels.has(d.id) ? d : (fresh.find((f) => f.id === d.id) ?? d))) }))
    void follow()
  }

  const load = async () => {
    set({ libraryState: 'loading' })
    const slow = setTimeout(() => set({ libraryState: 'waking' }), WAKING_AFTER_MS)
    const giveUpAt = Date.now() + KEEP_TRYING_MS
    try {
      for (;;) {
        try {
          const [loaded, limits] = await Promise.all([client.listDocuments(), client.getLimits()])
          clearTimeout(slow)
          const first = loaded.find((d) => d.status === 'ready')
          set((s) => ({
            documents: loaded,
            limits,
            libraryState: 'ready',
            open: s.open ?? (first ? { documentId: first.id, page: 1 } : null),
          }))
          void follow()
          return
        } catch (error) {
          if (Date.now() + RETRY_MS > giveUpAt) throw error
          await new Promise((r) => setTimeout(r, RETRY_MS))
        }
      }
    } catch {
      clearTimeout(slow)
      set({ libraryState: 'failed' })
    }
  }

  const startUpload = (file: File) => {
    // The document has its own id until the server gives it one.
    let id = `new-${crypto.randomUUID()}`
    const cancel = new AbortController()
    cancels.set(id, cancel)
    const extension = file.name.slice(file.name.lastIndexOf('.') + 1).toLowerCase()
    const placeholder: LibraryDocument = {
      id, key: id, name: file.name.replace(/\.[^.]+$/, ''), fileType: extension === 'docx' || extension === 'txt' || extension === 'md' ? extension : 'pdf',
      origin: 'yours', sizeBytes: file.size, pages: 0, pagesRead: 0, status: 'waiting',
    }
    set((s) => ({ documents: [...s.documents, placeholder] }))

    const change = (doc: Partial<LibraryDocument>) => {
      if (cancel.signal.aborted) return
      const was = id
      if (doc.id && doc.id !== was) {
        id = doc.id
        cancels.delete(was)
        cancels.set(id, cancel)
      }
      set((s) => ({ documents: s.documents.map((d) => (d.id === was ? { ...d, ...doc } : d)) }))
    }

    uploads = uploads.then(
      () =>
        new Promise<void>((next) => {
          if (cancel.signal.aborted) return next()
          client
            .upload(
              file,
              (doc) => {
                change(doc)
                // Once it has arrived, the server reads it while the following file is on its way.
                if (doc.status && doc.status !== 'uploading') next()
              },
              cancel.signal,
            )
            .catch((error: unknown) => change({ status: 'failed', error: message(error) }))
            .finally(() => {
              cancels.delete(id)
              next()
            })
        }),
    )
  }

  return {
    documents: [],
    libraryState: 'loading',
    limits: null,
    turns: [],
    activeTurnId: null,
    activeCitation: null,
    focusRequest: 0,
    open: null,
    reader: null,

    loadLibrary() {
      // The start page already asks for it, so the server is awake by the time somebody has a question.
      loading ??= load().finally(() => (loading = null))
      return loading
    },

    upload(files) {
      for (const file of files) startUpload(file)
    },

    async removeDocument(id) {
      const doc = get().documents.find((d) => d.id === id)
      cancels.get(id)?.abort()
      // A failed or cancelled upload may never have reached the server, so there may be nothing to remove.
      if (!id.startsWith('new-'))
        await client.removeDocument(id).catch((error: unknown) => {
          if (doc?.status !== 'failed') throw error
        })
      closeDocument(client, id)
      set((s) => {
        const documents = s.documents.filter((d) => d.id !== id)
        const next = documents.find((d) => d.status === 'ready')
        return {
          documents,
          reader: s.reader?.documentId === id ? null : s.reader,
          open: s.open?.documentId === id ? (next ? { documentId: next.id, page: 1 } : null) : s.open,
        }
      })
    },

    async ask(question, options) {
      const history = get()
        .turns.filter((t) => t.answer && t.answer.kind !== 'clarify')
        .map((t) => t.answer!.trace.standaloneQuestion)
      const id = crypto.randomUUID()
      const turn: Turn = { id, question, status: 'working', stage: null, segments: [], citations: [], answer: null }
      set((s) => ({ turns: [...s.turns, turn], activeTurnId: id, activeCitation: null }))
      try {
        for await (const event of client.ask({ question, history, skipCache: options?.skipCache })) {
          if (event.type === 'stage') patchTurn(id, { stage: event.stage })
          else if (event.type === 'segment') {
            const segments = [...(get().turns.find((t) => t.id === id)?.segments ?? [])]
            segments[event.index] = { text: event.text, citation: event.citation }
            patchTurn(id, { segments })
            if (event.citation) cite(id, [...current(id).filter((c) => c.n !== event.citation!.n), event.citation])
          } else if (event.type === 'done') {
            const { answer } = event
            patchTurn(id, {
              status: 'done',
              answer,
              segments: answer.segments.map((s) => ({ text: s.text, citation: answer.citations.find((c) => c.n === s.citation) ?? null })),
            })
            cite(id, answer.citations)
          }
        }
        if (get().turns.find((t) => t.id === id)?.status === 'working') throw new Error('The answer stopped before it was finished. Ask again.')
      } catch (error) {
        patchTurn(id, { status: 'failed', error: message(error) })
      }
    },

    selectTurn(turnId) {
      const first = get().turns.find((t) => t.id === turnId)?.citations[0]
      set((s) => ({
        activeTurnId: turnId,
        activeCitation: first?.n ?? null,
        open: first ? { documentId: first.documentId, page: first.page } : s.open,
      }))
    },
    showCitation: (turnId, c) =>
      set((s) => ({
        activeTurnId: turnId,
        activeCitation: c.n,
        open: { documentId: c.documentId, page: c.page },
        focusRequest: s.focusRequest + 1,
      })),
    openPage: (documentId, page) => set({ open: { documentId, page } }),
    openReader: (reader) => set((s) => ({ reader, focusRequest: s.focusRequest + 1 })),
  }
})

export const activeTurn = (s: MemoraState) => s.turns.find((t) => t.id === s.activeTurnId) ?? null

export const isWorking = (d: LibraryDocument) => d.status !== 'ready' && d.status !== 'failed'

function message(error: unknown): string {
  if (error instanceof TypeError) return 'Can’t reach the server. Check your connection and try again.'
  return error instanceof Error ? error.message : 'Something went wrong. Try again.'
}
