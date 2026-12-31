# Tahakom MLOps course v6.4
"""PII redaction for logs, traces and audit events (Day 5, Day 9, capstone M6).

Patterns cover what appears in ICOP support messages: Saudi national/iqama IDs,
Saudi mobile numbers, IBANs, card numbers, e-mail addresses. Redaction keeps a
short salted hash so two events about the same value can be correlated without
storing the value.
"""
from __future__ import annotations

import hashlib
import os
import re

SALT = os.environ.get("REDACTION_SALT", "course-demo-salt")

PATTERNS = [
    ("card", re.compile(r"\b(?:\d[ -]?){13,19}\b")),
    ("iban", re.compile(r"\bSA\d{2}(?:\s?[0-9A-Z]{4}){5}\b", re.I)),
    # citizen (1...) or iqama (2...); not the integer part of a Unix timestamp such as 1795682779.664
    ("national_id", re.compile(r"(?<!\.)\b[12]\d{9}\b(?!\.\d)")),
    ("phone", re.compile(r"(?:\+966|00966|0)?5\d(?:[ -]?\d){7}\b")),
    ("email", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
]


def _tag(kind: str, value: str) -> str:
    h = hashlib.sha256((SALT + value).encode()).hexdigest()[:8]
    return f"[{kind}:{h}]"


def redact(text: str) -> tuple[str, list[str]]:
    """Return (redacted_text, kinds_found)."""
    found = []
    for kind, pat in PATTERNS:
        def sub(m, kind=kind):
            found.append(kind)
            return _tag(kind, m.group(0))
        text = pat.sub(sub, text)
    return text, found
