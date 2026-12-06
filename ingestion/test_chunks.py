"""Preview chunking without calling any API:  python -m ingestion.test_chunks"""
from ingestion.chunker import chunk_pages
from ingestion.ingest import DEFAULT_PDF, MAX_TOKENS, OVERLAP_TOKENS
from ingestion.loaders import load_pdf

pages = load_pdf(str(DEFAULT_PDF))
print(f"Loaded {len(pages)} pages\n")

chunks = chunk_pages(pages, MAX_TOKENS, OVERLAP_TOKENS)

for c in chunks:
    print(f"--- chunk {c['chunk_index']} | page {c['page']} | {c['tokens']} tokens ---")
    print(c["content"], "\n")
