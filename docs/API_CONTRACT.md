# API contract

What the workspace expects from the FastAPI backend in `backend/`. The exact
shapes are the TypeScript types in `frontend/src/lib/api/types.ts`; field names
are camelCase on the wire.

Set `VITE_API_URL` and the UI switches from the in-browser demo engine to these
endpoints. Every request carries `X-Session-Id`, an anonymous UUID.

| Method and path | Returns |
|---|---|
| `GET /config` | Limits and setup the UI shows: `maxUploadMb`, `maxPages`, `maxDocuments`, `answerModel`, `runsLocally` |
| `GET /documents` | `LibraryDocument[]`: the shared library plus this session's uploads |
| `POST /documents` | `LibraryDocument`. Multipart field `file`. Returns at once with status `queued` or `reading` |
| `GET /documents/{id}` | `LibraryDocument`. Polled every 800 ms until `ready` or `failed` |
| `GET /documents/{id}/source` | The PDF itself (`application/pdf`), or `{ "pages": string[] }` for DOCX, TXT and MD. PDFs support `Range` requests, so a large file opens without loading all of it |
| `DELETE /documents/{id}` | 204. Only for this session's uploads |
| `POST /ask` | `text/event-stream` of `AnswerEvent` |

## Asking

Request body: `{ "question": string, "history": string[], "skipCache"?: boolean }`.
`history` holds the earlier *standalone* questions, oldest first.

Each event is one `data:` line of JSON, in this order:

1. `{ "type": "stage", "stage": "rewrite" | "cache" | "search" | "rerank" | "answer" }` as each step starts.
2. `{ "type": "segment", "index": 0, "text": "...", "citation": Citation | null }`. The same index is sent again with longer text while a sentence is being written, and its citation is known from the first word.
3. `{ "type": "done", "answer": Answer }`, which includes the full trace for the X-ray.

If something fails after the stream has started, the last event is `{ "type": "error", "detail": "..." }`
in place of `done`.

## Rules the UI depends on

- **`citation.quote` must be copied word for word from the page.** The viewer finds it by searching the page text, ignoring whitespace and hyphens. A paraphrase highlights nothing.
- **At most 3 citations per answer.** There are three highlighter colours, checked for colour-blind separation.
- **A cached answer is reused only when both questions lead to the same evidence.** Report `rejected` when wording was close but the evidence, a number or a condition differed.
- **`nearestQuestion` is only sent for the visitor's own questions.** Answers from the shared library are reused between visitors, but their wording is private.
- **Errors** use `{ "detail": "..." }`, and the text is shown to the visitor as is. Use 429 for rate limits.
- **Optional fields** (`error`, `nearestQuestion`, `similarity`) are left out when empty. Every other empty field is sent as `null`.
