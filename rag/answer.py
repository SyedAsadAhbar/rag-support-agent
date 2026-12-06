"""Generation: write an answer using only the retrieved chunks."""
import re

from google.genai import types

from rag.config import CHAT_MODEL, get_gemini
from rag.search import search

SYSTEM_PROMPT = """You are a helpful customer-support assistant for Florida Insurance Agency.
Answer the user's question using ONLY the context passages provided.
- Cite the page for each fact like this: (p. 6).
- If the context does not contain the answer, say you don't have that information
  and suggest calling (850) 994-9211. Never invent details such as prices or hours.
- Be concise and friendly."""


def build_context(chunks: list[dict]) -> str:
    return "\n\n".join(
        f"[Passage {i} | page {c['page']}]\n{c['content']}" for i, c in enumerate(chunks, 1)
    )


# ---- Small-talk shortcut -------------------------------------------------
# Greetings don't need the guide, so we skip embedding + search + LLM and reply instantly.
# Only messages made ENTIRELY of small talk match: "hi, what are your hours?" still searches.
GREETING = r"(hi|hello|hey|hiya|good (morning|afternoon|evening)|greetings)"
THANKS = r"(thanks|thank you|thx|ty|thanks a lot|thank you so much)"
BYE = r"(bye|goodbye|see you|see ya)"

SMALL_TALK = [
    (rf"^({GREETING})( there)?$", "Hello! 👋 How can I help you today? You can ask about coverage, offices, hours or how to get a quote."),
    (rf"^({THANKS})$", "You're welcome! Is there anything else I can help you with?"),
    (rf"^({BYE})$", "Goodbye! For anything else, call us at (850) 994-9211."),
    (r"^(ok|okay|cool|great|nice)$", "Glad to help! Anything else you'd like to know?"),
]


def small_talk_reply(message: str) -> str | None:
    """Return a canned reply if the message is pure small talk, else None."""
    text = re.sub(r"[^a-z ]", "", message.lower())   # drop punctuation and emoji: "Hello!!" -> "hello"
    text = re.sub(r"\s+", " ", text).strip()
    for pattern, reply in SMALL_TALK:
        if re.fullmatch(pattern, text):
            return reply
    return None


def answer(question: str, k: int = 5) -> dict:
    if (reply := small_talk_reply(question)) is not None:               # 0. Shortcut
        return {"answer": reply, "sources": []}

    chunks = search(question, k)                                        # 1. Retrieve
    prompt = f"Context:\n{build_context(chunks)}\n\nQuestion: {question}"  # 2. Augment
    res = get_gemini().models.generate_content(                         # 3. Generate
        model=CHAT_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT, temperature=0.1),
    )
    return {"answer": res.text, "sources": chunks}
