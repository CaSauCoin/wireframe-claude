"""Key-shaped strings never reach the disk: each match becomes [REDACTED:<kind>]."""
import re

_NOT_DONE = r"(?!\[REDACTED)"
PATTERNS = (
    ("pem_key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)", re.S)),
    ("sk_key", re.compile(r"(?<![A-Za-z0-9])sk-(?:ant-)?[A-Za-z0-9_-]{16,}")),
    ("github_token", re.compile(r"(?<![A-Za-z0-9])(?:gh[pous]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})")),
    ("aws_key", re.compile(r"(?<![A-Za-z0-9])AKIA[0-9A-Z]{16}(?![A-Za-z0-9])")),
    ("google_key", re.compile(r"(?<![A-Za-z0-9])AIza[0-9A-Za-z_-]{35}")),
    ("slack_token", re.compile(r"(?<![A-Za-z0-9])xox[abprs]-[A-Za-z0-9-]{10,}")),
    ("jwt", re.compile(r"(?<![A-Za-z0-9])eyJ[A-Za-z0-9_-]{5,}\.eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]+")),
    ("bearer", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{16,}")),
    ("secret_assignment", re.compile(r"(?i)\b(?:api[_-]?key|secret|token|password)[\"']?\s*[:=]\s*[\"']?" + _NOT_DONE + r"[^\s\"']{12,}")),
)


def redact(text):
    """(clean text, [kinds found, in order, no repeats])."""
    if not isinstance(text, str):
        return text, []
    kinds = []
    for kind, rx in PATTERNS:
        text, n = rx.subn("[REDACTED:%s]" % kind, text)
        if n and kind not in kinds:
            kinds.append(kind)
    return text, kinds


def has_secret(text):
    return bool(redact(text)[1])


def redact_value(v):
    """`v` with every string inside (values and keys of dicts, lists) redacted; the kinds are collected in a list."""
    kinds = []

    def walk(x):
        if isinstance(x, str):
            c, k = redact(x)
            kinds.extend(k)
            return c
        if isinstance(x, list):
            return [walk(i) for i in x]
        if isinstance(x, dict):
            return {(walk(k) if isinstance(k, str) else k): walk(i) for k, i in x.items()}
        return x

    return walk(v), kinds


def find_in(v):
    """True when any string inside `v` holds a secret."""
    return bool(redact_value(v)[1])
