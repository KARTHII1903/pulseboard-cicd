"""Application settings, read from environment variables with defaults."""

import math
import os
from dataclasses import dataclass, field

import httpx


def _parse_targets(raw: str) -> list[dict[str, str]]:
    """Parse 'name|url,name|url' into a list of target dicts."""
    targets = []
    names = set()
    for item in raw.split(","):
        if not item.strip():
            continue
        name, _, url = (part.strip() for part in item.partition("|"))
        try:
            parsed = httpx.URL(url)
        except httpx.InvalidURL:
            raise ValueError("Invalid URL in PROBE_TARGETS") from None
        if not name or len(name) > 100 or name.casefold() in names:
            raise ValueError("Target names must be unique and 1–100 characters long")
        if (
            not parsed.host
            or parsed.scheme not in {"http", "https"}
            or parsed.userinfo
            or len(url) > 500
        ):
            raise ValueError(
                "Use HTTP(S) URLs without credentials, up to 500 characters"
            )
        names.add(name.casefold())
        targets.append({"name": name, "url": url})
    return targets


def _timeout(raw: str) -> float:
    seconds = float(raw)
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("PROBE_TIMEOUT must be a finite positive number of seconds")
    return seconds


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "PulseBoard")
    version: str = os.getenv("APP_VERSION", "0.2.0")
    host: str = os.getenv("HOST", "0.0.0.0")
    port: int = int(os.getenv("PORT", "8000"))

    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./pulseboard.db")
    probe_timeout: float = _timeout(os.getenv("PROBE_TIMEOUT", "5"))
    probe_targets: list[dict[str, str]] = field(
        default_factory=lambda: _parse_targets(
            os.getenv(
                "PROBE_TARGETS",
                "GitHub|https://github.com,Example|https://example.com",
            )
        )
    )


settings = Settings()
