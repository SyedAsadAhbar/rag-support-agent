"""Load a PDF -> chunk it -> embed the chunks -> store everything in Supabase.

    python -m ingestion.ingest                      # the default guide PDF
    python -m ingestion.ingest path/to/file.pdf     # any PDF
    python -m ingestion.ingest file.pdf --force     # re-embed even if the file is unchanged
"""
import hashlib
import sys
from pathlib import Path

from pgvector import Vector
from psycopg.types.json import Jsonb

from ingestion.chunker import chunk_pages
from ingestion.loaders import load_pdf
from rag.config import ROOT, get_conn
from rag.embed import embed_texts

DEFAULT_PDF = ROOT / "Florida_Insurance_Agency_Guide.pdf"
MAX_TOKENS = 250      # chunk size: small enough that one chunk = one topic
OVERLAP_TOKENS = 40   # repeated text between neighbouring chunks, so nothing is cut off


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ingest(path: Path, force: bool = False) -> None:
    source_uri = path.name           # stable id for this document
    content_hash = file_hash(path)

    with get_conn() as conn:
        # 1. Skip work if this exact file was already ingested
        row = conn.execute(
            "select id, content_hash from documents where source_uri = %s", (source_uri,)
        ).fetchone()
        if row and row[1] == content_hash and not force:
            print(f"'{source_uri}' is unchanged, skipping (use --force to re-ingest).")
            return

        # 2. Load + chunk
        pages = load_pdf(str(path))
        chunks = chunk_pages(pages, MAX_TOKENS, OVERLAP_TOKENS)
        print(f"Loaded {len(pages)} pages -> {len(chunks)} chunks")

        # 3. Embed (one API call per 32 chunks)
        vectors: list[Vector] = embed_texts([c["content"] for c in chunks])
        print(f"Embedded {len(vectors)} chunks ({len(vectors[0].to_list())} dims each)")

        # 4. Store. `with conn.transaction()` = all-or-nothing: a crash leaves the old data intact.
        with conn.transaction():
            doc_id = conn.execute(
                """
                insert into documents (source_type, title, source_uri, content_hash)
                values ('pdf', %s, %s, %s)
                on conflict (source_uri) do update set content_hash = excluded.content_hash
                returning id
                """,
                (path.stem.replace("_", " "), source_uri, content_hash),
            ).fetchone()[0]

            conn.execute("delete from chunks where document_id = %s", (doc_id,))  # replace old chunks

            with conn.cursor() as cur:
                cur.executemany(
                    """
                    insert into chunks (document_id, chunk_index, page, content, metadata, embedding)
                    values (%s, %s, %s, %s, %s, %s)
                    """,
                    [
                        (doc_id, c["chunk_index"], c["page"], c["content"],
                         Jsonb({"tokens": c["tokens"]}), v)
                        for c, v in zip(chunks, vectors)
                    ],
                )
        print(f"Stored document #{doc_id} with {len(chunks)} chunks.")


if __name__ == "__main__":
    args = sys.argv[1:]
    force = "--force" in args
    files = [a for a in args if a != "--force"]
    ingest(Path(files[0]) if files else DEFAULT_PDF, force)
