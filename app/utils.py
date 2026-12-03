"""Small shared helpers."""
import re
from urllib.parse import urlparse


def parse_skill_list(raw: str | None) -> list[str]:
    """Parse a comma/newline/semicolon separated skill string, de-duplicated."""
    if not raw:
        return []
    items = re.split(r"[,;\n]+", raw)
    seen = set()
    result = []
    for item in items:
        cleaned = " ".join(item.strip().split())
        if not cleaned or len(cleaned) > 80:
            continue
        lowered = cleaned.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        result.append(cleaned)
    return result


def is_safe_local_url(target: str | None) -> bool:
    """Only allow same-site relative redirects (prevents open redirects)."""
    if not target:
        return False
    parsed = urlparse(target)
    return not parsed.netloc and not parsed.scheme and target.startswith("/")


def safe_redirect_target(target: str | None, fallback: str = "/") -> str:
    if is_safe_local_url(target) and not target.startswith("//"):
        return target
    return fallback
