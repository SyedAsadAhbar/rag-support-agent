"""Web server: serves the website and a chat API backed by the RAG pipeline.

    uvicorn web.server:app --reload       then open http://localhost:8000
"""
import re
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from rag.answer import answer
from web.whatsapp import router as whatsapp_router

STATIC = Path(__file__).parent / "static"
app = FastAPI(title="Florida Insurance Agency support bot")
app.include_router(whatsapp_router)  # WhatsApp webhook: /webhook/whatsapp


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)


class ChatResponse(BaseModel):
    answer: str
    pages: list[int]   # pages of the guide the answer was built from


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


# `def` (not `async def`): FastAPI runs it in a thread, so the slow Gemini/DB calls don't block others
@app.post("/api/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    try:
        result = answer(req.question.strip())
    except Exception as e:
        print("chat error:", repr(e))
        raise HTTPException(503, "The assistant is unavailable right now. Please call (850) 994-9211.")
    # show the pages the model actually cited, e.g. "(p. 6)"
    pages = sorted({int(p) for p in re.findall(r"p\.\s*(\d+)", result["answer"])})
    return ChatResponse(answer=result["answer"], pages=pages)
