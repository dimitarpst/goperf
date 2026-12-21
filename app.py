"""Entry point for Vercel, which looks for an `app` in app.py at the project root.

It serves goperf's MCP server over HTTP; the code is in src/goperf/web.py. The package
lives in src/, so put that folder on the import path first.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from goperf.web import app  # noqa: E402

__all__ = ["app"]
