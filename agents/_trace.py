import json
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Generator

from agents.config import TRACE_FILE
from agents.types import TraceEvent


def log_trace(agent: str, phase: str, payload: Any, duration_ms: int | None = None) -> None:
    event = TraceEvent(
        timestamp=datetime.now(timezone.utc).isoformat(),
        agent=agent,
        phase=phase,
        payload=payload if isinstance(payload, dict) else {"data": payload},
        duration_ms=duration_ms,
    )
    with TRACE_FILE.open("a", encoding="utf-8") as fh:
        fh.write(event.model_dump_json() + "\n")


@contextmanager
def timed_trace(agent: str, phase: str, payload: Any) -> Generator[None, None, None]:
    """Context manager that logs a trace entry with wall-clock duration."""
    start = time.monotonic()
    yield
    elapsed_ms = int((time.monotonic() - start) * 1000)
    log_trace(agent, phase, payload, duration_ms=elapsed_ms)
