import re
import tiktoken

# Rough token counter. Gemini tokenizes slightly differently, which is fine for sizing.
enc = tiktoken.get_encoding("cl100k_base")

def count_tokens(text):
    return len(enc.encode(text))

def split_sentences(text):
    # split after . ! ? or at blank lines
    parts = re.split(r"(?<=[.!?])\s+|\n{2,}", text)
    # Keep single line breaks: they separate table rows and bullet items,
    # which would otherwise run together ("Pace 9:00 AM ... Lakeland 9:00 AM ...").
    return [p.strip() for p in parts if p.strip()]

def chunk_text(text, max_tokens=500, overlap_tokens=60):
    sentences = split_sentences(text)
    chunks, current, current_tokens = [], [], 0

    for s in sentences:
        n = count_tokens(s)
        if current and current_tokens + n > max_tokens:
            chunks.append(" ".join(current))
            # carry the last few sentences into the next chunk as overlap
            carry, carry_tokens = [], 0
            for prev in reversed(current):
                t = count_tokens(prev)
                if carry_tokens + t > overlap_tokens:
                    break
                carry.insert(0, prev)
                carry_tokens += t
            current, current_tokens = carry, carry_tokens
        current.append(s)
        current_tokens += n

    if current:
        chunks.append(" ".join(current))
    return chunks


def chunk_pages(pages, max_tokens=500, overlap_tokens=60):
    """Chunk each page separately so every chunk keeps its page number."""
    out, idx = [], 0
    for p in pages:
        for c in chunk_text(p["text"], max_tokens, overlap_tokens):
            out.append({
                "chunk_index": idx,
                "page": p["page"],
                "content": c,
                "tokens": count_tokens(c),
            })
            idx += 1
    return out