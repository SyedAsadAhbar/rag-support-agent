"""Settings and connections shared by ingestion and querying."""
import os
from functools import lru_cache
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from google import genai
from pgvector.psycopg import register_vector

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

EMBED_MODEL = "gemini-embedding-001"   # text -> list of numbers
EMBED_DIM = 1024                       # must match vector(1024) in sql/schema.sql
CHAT_MODEL = "gemini-3.5-flash-lite"  # writes the final answer


@lru_cache  # create the client once and reuse it (a throwaway client gets closed mid-request)
def get_gemini() -> genai.Client:
    return genai.Client(api_key=os.environ["GEMINI_API_KEY"])


def get_conn() -> psycopg.Connection:
    # prepare_threshold=None: Supabase's connection pooler doesn't support prepared statements
    conn = psycopg.connect(os.environ["DATABASE_URL"], prepare_threshold=None)
    register_vector(conn)  # teach psycopg to send/receive the pgvector `vector` type
    return conn
