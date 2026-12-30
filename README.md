# Memora

Ask your documents a question and see the exact lines the answer came from.

**Try it live: [memora-ten-steel.vercel.app](https://memora-ten-steel.vercel.app)**, no sign-up needed.
It runs on free servers, so the first load can take about a minute. Uploads are deleted
after 24 hours. Free AI services read them, so add nothing confidential.

```mermaid
flowchart LR
  Q[Question] --> R[Rewrite follow-ups]
  R --> C{Asked before?}
  C -- same question --> A[Answer with evidence]
  C -- no --> S[Keyword + vector search]
  S --> K[Rerank top 20]
  K --> E{Similar question,<br/>same evidence?}
  E -- yes --> A
  E -- no --> L[Groq, OpenRouter or Gemini<br/>writes from the best 5<br/>and their neighbours]
  L --> A
```

## Run the frontend alone

It has an in-browser demo engine, so it needs no backend and no keys.

```bash
cd frontend
npm install
npm run dev      # http://localhost:5173
```

## Run it with the backend

Needs a Supabase project and free keys from Groq and Google AI Studio.

```bash
cd backend
uv sync                          # Python 3.12
cp .env.example .env             # then fill it in; it is never committed
uv run python -m scripts.setup   # tables, file bucket, sample documents
uv run uvicorn app.main:app --port 8000
```

Then put `VITE_API_URL=http://localhost:8000` in `frontend/.env` and restart the frontend.

## Tests

```bash
cd frontend && npm test
cd backend && uv run pytest
```

Backend tests need no keys. They use a real Postgres with pgvector, which starts
by itself, and the real reranker. Only the embedding and language models are stand-ins.

## Does it answer correctly?

```bash
cd backend && uv run python -m evals.run --neighbours 0 2
```

This asks 30 questions with known answers about four fictional documents, using the real models and a database
of its own on your computer. It needs the Gemini and Groq keys. The first run takes about 15 minutes, because it waits for Groq's
free limit, and it uses about half of the 100 answers a day that Groq gives
this model, which the app shares. After that, saved replies are used. Result with `openai/gpt-oss-120b`:

| | Without neighbours | With neighbours |
|---|---|---|
| Answers in sections that were cut (9) | 8 | **9** |
| Answers in one passage of a long section (7) | 7 | 7 |
| Answers in short sections (8) | 8 | 8 |
| Not in the documents, and said so (6) | 6 | 6 |
| **All 30** | **29** | **30** |
| Tokens a question | 1,045 | 1,083 |

The one difference is "How long must a room be aired after a class B spill?": twenty minutes without neighbours, which is
the general rule, and an hour with them, which is right. It came out the same way when asked again. The documents are
short, so this shows that neighbours help, not how good answers are on any document.

## How a question is answered

1. **Rewrite.** A follow-up becomes a complete question. Questions that are already complete skip the model.
2. **Check earlier answers.** The same question over the same documents is answered from the
   database at once. Nothing is reused after a document is added or removed.
3. **Search.** Postgres runs keyword and vector search together and fuses the two rankings.
4. **Rerank.** A small cross-encoder inside the API reorders the best 20 passages. If a very similar
   question led to the same evidence, with the same numbers and conditions, its answer is reused.
5. **Add the neighbours.** Search works best on small passages, but a long section is cut into several, and one can
   start with "For class B this is an hour". So the best 2 passages bring along the ones just before and
   after them, if they are under the same heading, in reading order.
6. **Answer.** The model sees these passages as labelled sentences. It names its evidence first and then
   writes, so each word appears on screen already tied to its source. It never types
   a quote, so every highlight is word for word. A claim without evidence is dropped, and a number
   its evidence doesn't contain is replaced by the source's own sentence. If one passage is clearly the best
   match and the model leaves it out, or finds no answer, its own words are added.

If a model is rate limited or fails, the next one takes over: Groq, then OpenRouter, then Gemini.

## Use a local model

Set `LOCAL_LLM_MODEL` in `backend/.env` to an Ollama model and restart the API. Every answer and
rewrite then runs on your computer. Search still uses Gemini's embeddings. On 14 questions about the
sample documents, `qwen3:4b-instruct-2507-q4_K_M` answered all 14 correctly in about 19 seconds each
on a laptop processor, against about 2 seconds with Groq.

## Limits

Files can be up to 100 MB and 500 pages, five per visitor, and are deleted after 24 hours. Supabase's free
plan stores at most 50 MB per file and 1 GB in all, so larger files are stored in parts and uploads stop
at 700 MB in total. Very long texts can also use up the day's free Gemini embeddings.

Each network address gets 8 questions a minute, 40 a day, and 20 uploads a day. Addresses are stored
only as keyed hashes, for two days. All limits are settings in `backend/app/core/config.py`.

## Deploy

1. **Supabase:** fill in `backend/.env` and run `scripts.setup` once.
2. **Render:** New > Blueprint, pick this repository, and type in the keys it asks for.
3. **Vercel:** import the repository with root directory `frontend`, and set `VITE_API_URL` to the Render address.
4. Set `CORS_ORIGINS` on Render to the Vercel address, and `API_URL` in `.github/workflows/keep-awake.yml` to the Render address.
   GitHub can start scheduled runs hours late, so also let a free monitor open `/health` every 5 minutes.
5. Ask one question, then set `TRUSTED_PROXIES` to the number in Render's log. Until then all visitors share one limit.

## Layout

```
backend/
  app/
    api/routes/        documents, ask, health
    core/              settings, errors, wiring
    db/                connection pool, migrations, document queries
    providers/         Groq, OpenRouter, Gemini, rerankers, file storage
    schemas/           the wire format
    services/          ingestion, retrieval, generation, and the assistant that joins them
  scripts/setup.py     prepares a new Supabase project
  evals/               30 questions with known answers, and the program that scores them
  tests/
supabase/migrations/   tables and the hybrid search function, in their own schema, "folio" (the app's first name)
frontend/src/
  app/                 routes, navigation and state
  components/          icons, wordmark, theme switch
  features/
    landing/           start page, running live examples
    ask/               questions, answers, composer
    documents/         uploads and the document library
    evidence/          page viewer, highlights, lamp, threads
    how/               how an answer is formed, step by step
    xray/              the full record of one answer
  lib/
    api/               contract, demo client, HTTP client
    engine/            the demo's retrieval, rewriting and cache
    pdf/               pdf.js loading, text extraction, quote finding
  styles/              design tokens and base styles
sample-docs/           fictional PDFs and the script that builds them
docs/API_CONTRACT.md   what the frontend and backend agree on
```

## What the demo engine does and doesn't do

It runs real keyword search (BM25), vector similarity, rank fusion, reranking,
follow-up rewriting and an evidence-checked answer cache, all in the browser.
It has no language model: answers are sentences quoted from the documents, and
similarity compares wording rather than meaning.

## Design rules

- The app is black, white and cool grey. Colour (yellow, rose, violet) marks evidence and nothing else.
- Three evidence colours at most, checked for colour-blind separation in light and dark.
- Schibsted Grotesk for the app, Source Serif 4 only for a document's own words.
- Motion shows where something came from or what changed. It respects the reduced-motion setting.
