"""
Per-thread cache of the last ChronoChartResult (JSON on disk).

Lets follow-up emails in the same Inkbox thread merge addenda onto the prior
structured timeline (e.g. first reply 1–5, second reply 1–6) without a database.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from app.models import ChronoChartResult

_CACHE_DIRNAME = ".chronochart_cache"
_UUID_RE = re.compile(r"^[0-9a-fA-F-]{36}$")


def _cache_root() -> Path:
    root = Path(__file__).resolve().parent.parent / _CACHE_DIRNAME
    root.mkdir(parents=True, exist_ok=True)
    return root


def _safe_thread_id(thread_id: str) -> str | None:
    s = (thread_id or "").strip()
    if not s or not _UUID_RE.match(s):
        return None
    return s


def load_cached_result(thread_id: str | None) -> ChronoChartResult | None:
    safe = _safe_thread_id(thread_id or "")
    if not safe:
        return None
    path = _cache_root() / f"{safe}.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return ChronoChartResult.model_validate(data).sorted_by_sequence()
    except Exception:
        return None


def save_cached_result(thread_id: str | None, result: ChronoChartResult) -> None:
    safe = _safe_thread_id(thread_id or "")
    if not safe:
        return
    path = _cache_root() / f"{safe}.json"
    path.write_text(
        json.dumps(result.model_dump(mode="json"), indent=2),
        encoding="utf-8",
    )
