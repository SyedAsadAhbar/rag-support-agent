"""Turn text into embeddings (lists of 1024 numbers) with Gemini."""
from google.genai import types
from pgvector import Vector

from rag.config import EMBED_DIM, EMBED_MODEL, get_gemini

BATCH_SIZE = 32  # how many texts to send per API call


def _embed(texts: list[str], task_type: str) -> list[Vector]:
    client = get_gemini()
    vectors = []
    for i in range(0, len(texts), BATCH_SIZE):
        res = client.models.embed_content(
            model=EMBED_MODEL,
            contents=texts[i : i + BATCH_SIZE],
            config=types.EmbedContentConfig(
                output_dimensionality=EMBED_DIM,  # shrink Gemini's 3072 numbers to 1024
                task_type=task_type,
            ),
        )
        # results come back in the same order as the inputs
        vectors += [Vector(e.values) for e in res.embeddings]
    return vectors


# Gemini embeds documents and questions slightly differently ("task type"),
# which makes a short question land closer to the passage that answers it.
def embed_texts(texts: list[str]) -> list[Vector]:
    return _embed(texts, "RETRIEVAL_DOCUMENT")


def embed_query(text: str) -> Vector:
    return _embed([text], "RETRIEVAL_QUERY")[0]
