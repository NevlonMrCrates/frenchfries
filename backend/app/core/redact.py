"""Resume redaction before LLM calls."""

from __future__ import annotations

import re


def redact_resume(text: str) -> str:
    redacted = re.sub(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", "[REDACTED]", text)
    redacted = re.sub(r"(?<!\d)(?:\+?91[- ]?)?[6-9]\d{9}(?!\d)", "[REDACTED]", redacted)
    redacted = re.sub(r"(?i)\b(?:Aadhaar|PAN|SSN)\b(?:\s*(?:is|:|-|#))?\s*[A-Z0-9-]{6,}\b",
                      "[REDACTED]", redacted)
    return redacted
