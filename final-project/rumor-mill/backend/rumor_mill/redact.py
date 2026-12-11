"""Remove API keys from text before it is stored, shown or sent to a model.

Provider errors can echo a key (OpenAI's "Incorrect API key provided: sk-proj-****abcd" shows its
start and end), and those messages end up in run reasons, worker errors and tool results. Every
place that persists or returns error text passes it through `redact` (NFR-3, NFR-7)."""

from __future__ import annotations

import os
import re
from typing import Any

_PATTERNS = [
    # A key starts a token: without the lookbehind, "face-mask-..." or "assessing-risk-..." in a URL
    # became "face-ma[redacted key]" (found Dec 3 in the confirm runs' event logs).
    re.compile(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_\-*.]{6,}"),    # OpenAI keys, full or masked
    re.compile(r"(?<![A-Za-z0-9])tvly-[A-Za-z0-9_\-*.]{6,}"),  # Tavily keys
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9_\-.=]{8,}"),
]
_ENV_KEYS = ("OPENAI_API_KEY", "TAVILY_API_KEY")
MASK = "[redacted key]"


def redact(text: str | None) -> str | None:
    if not text:
        return text
    for name in _ENV_KEYS:  # the exact configured keys, wherever they appear
        value = os.environ.get(name)
        if value and len(value) >= 8:
            text = text.replace(value, MASK)
    for pattern in _PATTERNS:
        text = pattern.sub(lambda m: (m.group(1) if m.groups() else "") + MASK, text)
    return text


def redact_value(value: Any) -> Any:
    """Redact every string inside a JSON-like value."""
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {k: redact_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_value(v) for v in value]
    return value
