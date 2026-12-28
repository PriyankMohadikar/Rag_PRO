-- Reused answers, and counters for rate limits.

create table folio.answer_cache (
  id           uuid primary key default gen_random_uuid(),
  -- Fingerprint of exactly the documents that were searched. Adding or removing one changes it,
  -- so an answer is never reused for a different set of documents, or by someone who can't see them.
  corpus       text not null,
  -- Set when the answer may draw on a visitor's own uploads. Null when only the library was searched.
  session_id   uuid,
  -- Who asked first. Their wording is never shown to anyone else.
  asked_by     uuid not null,
  question     text not null,
  question_key text not null,
  embedding    extensions.vector(768) not null,
  -- The passage that ranked first, and every passage the answer cites.
  top_passage  uuid not null,
  cited        uuid[] not null,
  kind         text not null check (kind in ('answer', 'not-found')),
  answer       jsonb not null,
  hits         integer not null default 0,
  created_at   timestamptz not null default now(),
  expires_at   timestamptz not null,
  unique (corpus, question_key)
);

create index answer_cache_session on folio.answer_cache (session_id) where session_id is not null;
create index answer_cache_expiry on folio.answer_cache (expires_at);
alter table folio.answer_cache enable row level security;

create table folio.rate_counters (
  -- Rule name plus a keyed hash of the visitor's address. The address itself is never stored.
  bucket       text not null,
  window_start timestamptz not null,
  used         integer not null default 1,
  primary key (bucket, window_start)
);

create index rate_counters_age on folio.rate_counters (window_start);
alter table folio.rate_counters enable row level security;
