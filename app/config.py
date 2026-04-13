from __future__ import annotations

import os
from dataclasses import dataclass


def _max_completion_tokens_from_env() -> int | None:
    """Only set when OPENAI_MAX_COMPLETION_TOKENS is explicitly provided (optional tuning)."""
    raw = os.getenv("OPENAI_MAX_COMPLETION_TOKENS")
    if raw is None or not str(raw).strip():
        return None
    raw = str(raw).strip()
    if raw.lower() in ("0", "none", "off"):
        return None
    return max(256, int(raw))


@dataclass(frozen=True)
class Settings:
    openai_api_key: str | None
    openai_model: str
    openai_max_completion_tokens: int | None

    inkbox_api_key: str | None
    # Agent handle string (e.g. chronochart-agent), not a UUID — used with create_identity / get_identity
    inkbox_identity_id: str | None


def load_settings() -> Settings:
    return Settings(
        openai_api_key=os.getenv("OPENAI_API_KEY"),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        openai_max_completion_tokens=_max_completion_tokens_from_env(),
        inkbox_api_key=os.getenv("INKBOX_API_KEY"),
        inkbox_identity_id=(os.getenv("INKBOX_IDENTITY_ID") or "").strip() or None,
    )

