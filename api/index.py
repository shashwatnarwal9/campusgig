"""Vercel entry point: the whole FastAPI app as one Python serverless function.

vercel.json rewrites /api/*, /media/*, /health and the API docs here; the app
sees the original path, so its routes are exactly the ones used in development.
"""

import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "code" / "backend"
sys.path.insert(0, str(BACKEND))

from app.main import app  # noqa: E402

__all__ = ["app"]
