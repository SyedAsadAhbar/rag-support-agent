"""Retrieval: find the chunks most relevant to a question."""
from rag.config import get_conn
from rag.embed import embed_query


def search(question: str, k: int = 5) -> list[dict]:
    """Hybrid search (meaning + keywords) via the match_chunks SQL function."""
    qvec = embed_query(question)
    with get_conn() as conn:
        rows = conn.execute(
            "select id, page, content, title, score from match_chunks(%s, %s, %s)",
            (question, qvec, k),
        ).fetchall()
    return [
        {"id": r[0], "page": r[1], "content": r[2], "title": r[3], "score": float(r[4])}
        for r in rows
    ]
