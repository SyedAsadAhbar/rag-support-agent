-- =====================================================================
-- RAG schema for Supabase (Postgres + pgvector)
-- Safe to re-run: every statement is idempotent.
-- =====================================================================

create extension if not exists vector;

-- One row per source file (PDF, web page, ...)
create table if not exists documents (
  id           bigserial primary key,
  source_type  text not null,              -- e.g. 'pdf'
  title        text not null,
  source_uri   text not null unique,       -- file name / URL; used to find the doc again
  content_hash text not null,              -- sha256 of the file: lets us skip unchanged files
  created_at   timestamptz default now()
);

-- One row per chunk of text, with its embedding
create table if not exists chunks (
  id          bigserial primary key,
  document_id bigint not null references documents(id) on delete cascade,
  chunk_index int    not null,             -- order of the chunk inside the document
  content     text   not null,             -- the chunk text itself
  page        int,                         -- page number, for citations
  metadata    jsonb default '{}'::jsonb,   -- anything extra (token count, ...)
  embedding   vector(1024),                -- mistral-embed output: 1024 numbers
  -- keyword-search version of the content, maintained by Postgres automatically
  fts         tsvector generated always as (to_tsvector('english', content)) stored
);

-- No duplicate chunks for the same document
do $$ begin
  alter table chunks add constraint chunks_document_chunk_key unique (document_id, chunk_index);
exception when duplicate_object or duplicate_table then null; end $$;

-- Fast "find similar vectors" (cosine distance), fast keyword search, fast FK lookups
create index if not exists chunks_embedding_idx on chunks using hnsw (embedding vector_cosine_ops);
create index if not exists chunks_fts_idx       on chunks using gin (fts);
create index if not exists chunks_document_idx  on chunks (document_id);

-- Supabase exposes public tables through its REST API using the public "anon" key.
-- RLS with no policies = that API can't read or write these tables.
-- Our Python scripts connect as the 'postgres' role, which bypasses RLS.
alter table documents enable row level security;
alter table chunks    enable row level security;

-- ---------------------------------------------------------------------
-- Hybrid search: combine meaning (vector) + exact words (full text)
-- using Reciprocal Rank Fusion (RRF):
--     score = 1/(k + rank_in_vector_list) + 1/(k + rank_in_keyword_list)
-- A chunk ranked high in either list (or both) floats to the top.
-- ---------------------------------------------------------------------
create or replace function match_chunks(
  query_text      text,
  query_embedding vector(1024),
  match_count     int = 5,
  rrf_k           int = 50
)
returns table (id bigint, page int, content text, title text, score float8)
language sql stable
set search_path = public, extensions
as $$
  with semantic as (
    select c.id, row_number() over (order by c.embedding <=> query_embedding) as rank
    from chunks c
    order by c.embedding <=> query_embedding
    limit match_count * 4
  ),
  keyword as (
    select c.id, row_number() over (order by ts_rank_cd(c.fts, q) desc) as rank
    from chunks c, websearch_to_tsquery('english', query_text) q
    where c.fts @@ q
    order by ts_rank_cd(c.fts, q) desc
    limit match_count * 4
  )
  select c.id, c.page, c.content, d.title,
         coalesce(1.0 / (rrf_k + s.rank), 0) + coalesce(1.0 / (rrf_k + k.rank), 0) as score
  from semantic s
  full outer join keyword k using (id)
  join chunks c    on c.id = coalesce(s.id, k.id)
  join documents d on d.id = c.document_id
  order by score desc
  limit match_count;
$$;

-- The function is only for our backend, not the public API
revoke execute on function match_chunks(text, vector, int, int) from public, anon, authenticated;
