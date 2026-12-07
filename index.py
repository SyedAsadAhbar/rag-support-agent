"""Vercel entrypoint: Vercel looks for a FastAPI `app` in a root file such as index.py.

Locally you can still run:  uvicorn web.server:app --reload
"""
from web.server import app  # noqa: F401
