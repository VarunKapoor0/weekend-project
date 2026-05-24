import json
from typing import TypeVar

import anthropic
from pydantic import ValidationError

from agents.config import ANTHROPIC_MODEL

T = TypeVar("T")


def _strip_fences(text: str) -> str:
    """Remove markdown code fences if Claude wrapped the JSON in them."""
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        inner = lines[1:-1] if lines[-1].strip() == "```" else lines[1:]
        text = "\n".join(inner).strip()
    return text


def call_and_parse(
    client: anthropic.Anthropic,
    system: str,
    messages: list[dict],
    target_class: type[T],
) -> T:
    """Call Claude, parse the JSON response into target_class, retry once on failure."""
    last_exc: Exception | None = None
    for attempt in range(2):
        response = client.messages.create(
            model=ANTHROPIC_MODEL,
            max_tokens=4096,
            system=system,
            messages=messages,
        )
        raw = response.content[0].text
        text = _strip_fences(raw)
        try:
            data = json.loads(text)
            return target_class.model_validate(data)  # type: ignore[attr-defined]
        except (json.JSONDecodeError, ValidationError) as exc:
            last_exc = exc
            if attempt == 0:
                messages = [
                    *messages,
                    {"role": "assistant", "content": raw},
                    {
                        "role": "user",
                        "content": (
                            f"Your response failed validation with this error:\n\n{exc}\n\n"
                            "Fix the error and return only a valid JSON object, nothing else."
                        ),
                    },
                ]
    raise last_exc  # type: ignore[misc]
