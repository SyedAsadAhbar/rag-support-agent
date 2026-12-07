"""WhatsApp channel via Meta's WhatsApp Cloud API.

How it works:
  1. A customer messages your WhatsApp Business number.
  2. Meta POSTs the message to our webhook:  POST /webhook/whatsapp
  3. We run the same RAG pipeline as the website and send the answer back through the Graph API.
     On a normal server this happens in the background after we've replied "200 OK" to Meta;
     on Vercel it happens before replying (see RUN_INLINE).

Meta setup values go in .env (see README "WhatsApp" section):
  WHATSAPP_TOKEN            access token (System User token for production)
  WHATSAPP_PHONE_NUMBER_ID  ID of the business phone number that sends replies
  WHATSAPP_VERIFY_TOKEN     any secret string you invent; Meta echoes it once to verify the webhook
  META_APP_SECRET           App secret; used to check that webhook calls really come from Meta
"""
import hashlib
import hmac
import json
import os
import re
from collections import OrderedDict

import httpx
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import PlainTextResponse

from rag.answer import answer

GRAPH_VERSION = os.getenv("WHATSAPP_GRAPH_VERSION", "v25.0")
# On serverless hosts (Vercel sets VERCEL=1) the function may be frozen as soon as the
# response is sent, so background work could be lost: there we answer before responding.
RUN_INLINE = bool(os.getenv("VERCEL")) or os.getenv("WHATSAPP_INLINE") == "1"
FALLBACK = "Sorry, I can't answer right now. Please call us at (850) 994-9211."

router = APIRouter()
_seen_ids: OrderedDict[str, None] = OrderedDict()  # recent message IDs, to ignore Meta's re-sends


def _env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"{name} is not set in .env")
    return value


# ---- 1. One-time webhook verification ------------------------------------
# When you save the webhook URL in the Meta dashboard, Meta calls
#   GET /webhook/whatsapp?hub.mode=subscribe&hub.verify_token=...&hub.challenge=123
# and expects the challenge echoed back, but only if the verify token matches ours.
@router.get("/webhook/whatsapp")
def verify(request: Request):
    p = request.query_params
    if p.get("hub.mode") == "subscribe" and p.get("hub.verify_token") == os.getenv("WHATSAPP_VERIFY_TOKEN"):
        return PlainTextResponse(p.get("hub.challenge", ""))
    raise HTTPException(403, "Verification failed")


# ---- 2. Incoming messages -------------------------------------------------
def _signature_ok(body: bytes, header: str | None) -> bool:
    """Meta signs every call with HMAC-SHA256(app secret, raw body). Reject anything else."""
    if not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(_env("META_APP_SECRET").encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))


def _already_seen(message_id: str) -> bool:
    if message_id in _seen_ids:
        return True
    _seen_ids[message_id] = None
    if len(_seen_ids) > 1000:
        _seen_ids.popitem(last=False)
    return False


@router.post("/webhook/whatsapp")
async def receive(request: Request, background: BackgroundTasks):
    body = await request.body()
    if not _signature_ok(body, request.headers.get("X-Hub-Signature-256")):
        raise HTTPException(401, "Bad signature")

    payload = json.loads(body)
    # Payload shape: entry[] -> changes[] -> value -> messages[] (status updates have no "messages")
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            for msg in change.get("value", {}).get("messages", []):
                if _already_seen(msg["id"]):
                    continue
                sender = msg["from"]  # customer's phone number, e.g. "15551234567"
                if msg.get("type") == "text":
                    job = (handle_text, sender, msg["text"]["body"], msg["id"])
                else:
                    job = (send_text, sender, "I can only read text messages for now. Please type your question.")
                if RUN_INLINE:
                    await run_in_threadpool(*job)   # serverless: finish the reply before responding
                else:
                    background.add_task(*job)       # normal server: respond to Meta first, reply after
    return {"status": "ok"}


# ---- 3. Answer + reply ----------------------------------------------------
def to_whatsapp_format(text: str) -> str:
    """WhatsApp uses *bold* (single asterisks); the model writes **bold** and '* ' bullets."""
    text = re.sub(r"^\s*[*-] ", "• ", text, flags=re.MULTILINE)   # "* item" -> "• item"
    return re.sub(r"\*\*(.+?)\*\*", r"*\1*", text)


def handle_text(sender: str, text: str, message_id: str) -> None:
    mark_read(message_id)
    try:
        reply = answer(text.strip()[:500])["answer"]
    except Exception as e:
        print("whatsapp answer error:", repr(e))
        reply = FALLBACK
    send_text(sender, to_whatsapp_format(reply))


def _graph_post(payload: dict) -> None:
    url = f"https://graph.facebook.com/{GRAPH_VERSION}/{_env('WHATSAPP_PHONE_NUMBER_ID')}/messages"
    r = httpx.post(url, json=payload, timeout=15,
                   headers={"Authorization": f"Bearer {_env('WHATSAPP_TOKEN')}"})
    if r.status_code >= 400:
        print("whatsapp send error:", r.status_code, r.text[:300])


def send_text(to: str, text: str) -> None:
    _graph_post({
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"body": text[:4096]},  # WhatsApp's text limit
    })


def mark_read(message_id: str) -> None:
    """Shows blue ticks to the customer while we think."""
    _graph_post({"messaging_product": "whatsapp", "status": "read", "message_id": message_id})
