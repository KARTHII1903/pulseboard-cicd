"""Application settings, read from environment variables with defaults."""
import os
from dataclasses import dataclass, field


def _parse_targets(raw: str) -> list[dict[str, str]]:
    """Parse 'name|url,name|url' into a list of target dicts."""
    targets = []
    for item in raw.split(","):
        item = item.strip()
        if not item or "|" not in item:
            continue
        name, url = item.split("|", 1)
        targets.append({"name": name.strip(), "url": url.strip()})
    return targets


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "PulseBoard")
    version: str = os.getenv("APP_VERSION", "0.1.0")
    host: str = os.getenv("HOST", "0.0.0.0")
    port: int = int(os.getenv("PORT", "8000"))

    database_url: str = os.getenv(
        "DATABASE_URL",
        "sqlite:///./pulseboard.db"
    )
    probe_timeout: float = float(os.getenv("PROBE_TIMEOUT", "5"))
    probe_targets: list[dict[str, str]] = field(
        default_factory=lambda: _parse_targets(
            os.getenv(
                "PROBE_TARGETS",
                "GitHub|https://github.com,Example|https://example.com",
            )
        )
    )


settings = Settings()
