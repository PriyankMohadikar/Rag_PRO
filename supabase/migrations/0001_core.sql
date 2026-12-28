-- Folio Cloud core schema: documents, their passages, and hybrid search.

create schema if not exists extensions;
create extension if not exists vector with schema extensions;

-- A schema of its own, so Folio can share a Supabase project with other apps. Supabase's
-- public API only serves the "public" schema, so nothing here is reachable through it.
create schema if not exists folio;

create table folio.documents (
  id              uuid primary key default gen_random_uuid(),
  -- Null means the shared demo library. Otherwise only this visitor sees it.
  session_id      uuid,
  name            text not null,
  file_type       text not null check (file_type in ('pdf', 'docx', 'txt', 'md')),
  size_bytes      integer not null,
  sha256          text not null,
  storage_path    text not null,
  pages           integer not null default 0,
  pages_read      integer not null default 0,
  status          text not null default 'queued' check (status in ('queued', 'reading', 'ready', 'failed')),
  error           text,
  -- What the viewer shows for formats that have no pages of their own. Null for PDFs.
  text_pages      text[],
  embedding_model text,
  created_at      timestamptz not null default now(),
  expires_at      timestamptz
);

create index documents_session on folio.documents (session_id);
create index documents_expiry on folio.documents (expires_at) where expires_at is not null;
create unique index documents_library_file on folio.documents (sha256) where session_id is null;

create table folio.passages (
  id           uuid primary key default gen_random_uuid(),
  document_id  uuid not null references folio.documents (id) on delete cascade,
  position     integer not null,
  page         integer not null,
  heading_path text[] not null,
  -- heading_path as plain text: array_to_string can't be used in a generated column.
  heading      text not null,
  content      text not null,
  search       tsvector generated always as (
                 setweight(to_tsvector('english', heading), 'A') || setweight(to_tsvector('english', content), 'B')
               ) stored,
  -- Matches EMBEDDING_DIMENSIONS.
  embedding    extensions.vector(768) not null,
  unique (document_id, position)
);

create index passages_search on folio.passages using gin (search);

-- There is deliberately no HNSW index on passages.embedding. Each visitor searches the
-- shared library plus their own uploads, a few hundred rows found through document_id,
-- and an exact scan of those is fast and never misses. An HNSW index looks for neighbours
-- across every visitor's uploads first and filters afterwards, so it can lose good matches.

-- Only the backend talks to the database, as its owner. Row security with no policies
-- keeps everyone else out even if the schema is exposed by mistake.
alter table folio.documents enable row level security;
alter table folio.passages enable row level security;

-- Runs keyword and vector search side by side and fuses the ranks (reciprocal rank fusion).
-- Both ranks are returned as well, for the X-ray.
create function folio.hybrid_search(
  query_text      text,
  query_embedding extensions.vector(768),
  visitor         uuid,
  lane_size       integer default 20,
  rrf_k           integer default 60
)
returns table (
  id uuid, document_id uuid, page integer, heading_path text[], content text,
  keyword_rank integer, similarity_rank integer, fused_score double precision
)
language sql stable
set search_path = folio, extensions
as $$
  with visible as materialized (
    select p.id, p.search, p.embedding
    from passages p
    join documents d on d.id = p.document_id
    where d.status = 'ready'
      and (d.session_id is null or d.session_id = visitor)
      and (d.expires_at is null or d.expires_at > now())
  ),
  -- A question rarely shares every word with its answer, so match any of them and let the rank sort it out.
  words as (
    select replace(plainto_tsquery('english', query_text)::text, ' & ', ' | ')::tsquery as query
  ),
  keyword as (
    select v.id, row_number() over (order by ts_rank(v.search, w.query) desc, v.id)::integer as rank
    from visible v, words w
    where v.search @@ w.query
    order by rank
    limit lane_size
  ),
  similar_ as (
    select v.id, row_number() over (order by v.embedding <=> query_embedding, v.id)::integer as rank
    from visible v
    order by rank
    limit lane_size
  ),
  fused as (
    select coalesce(k.id, s.id) as id, k.rank as keyword_rank, s.rank as similarity_rank,
           coalesce(1.0 / (rrf_k + k.rank), 0)::double precision
             + coalesce(1.0 / (rrf_k + s.rank), 0)::double precision as score
    from keyword k
    full join similar_ s on s.id = k.id
  )
  select p.id, p.document_id, p.page, p.heading_path, p.content, f.keyword_rank, f.similarity_rank, f.score
  from fused f
  join passages p on p.id = f.id
  order by f.score desc, p.id
$$;

-- How many passages a visitor's question is searched against, for the X-ray.
create function folio.visible_passages(visitor uuid) returns integer
language sql stable
set search_path = folio
as $$
  select count(*)::integer
  from passages p
  join documents d on d.id = p.document_id
  where d.status = 'ready'
    and (d.session_id is null or d.session_id = visitor)
    and (d.expires_at is null or d.expires_at > now())
$$;
