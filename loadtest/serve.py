"""Serve the API for load testing, using the saved catalog page and no database."""

import os
import sys
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app as app_module  # noqa: E402
from scrape import parse_calendar  # noqa: E402

# Fake traffic must never reach the real subscriber counts.
for name in ("SUPABASE_URL", "SUPABASE_KEY", "VERCEL"):
    os.environ.pop(name, None)

events = parse_calendar((ROOT / "tests" / "catalog_fixture.html").read_text())
app_module.fetch_events = lambda: events

uvicorn.run(app_module.app, host="127.0.0.1", port=8001, access_log=False, log_level="warning")
