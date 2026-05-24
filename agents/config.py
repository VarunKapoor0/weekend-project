import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------

ANTHROPIC_MODEL = "claude-sonnet-4-5"

# ---------------------------------------------------------------------------
# API credentials
# ---------------------------------------------------------------------------

ANTHROPIC_API_KEY: str = os.environ["ANTHROPIC_API_KEY"]
GITHUB_TOKEN: str = os.environ["GITHUB_TOKEN"]

# ---------------------------------------------------------------------------
# GitHub defaults
# ---------------------------------------------------------------------------

GITHUB_OWNER = "VarunKapoor0"

GITHUB_API_BASE = "https://api.github.com"

GITHUB_HEADERS = {
    "Authorization": f"Bearer {GITHUB_TOKEN}",
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
}

# ---------------------------------------------------------------------------
# Trace file
# ---------------------------------------------------------------------------

TRACE_FILE = Path("trace.jsonl")
