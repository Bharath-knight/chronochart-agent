from __future__ import annotations

import json
from typing import Any

from openai import OpenAI

from app.config import load_settings
from app.models import ChronoChartResult, parse_result


SYSTEM_PROMPT = """You extract psychiatric or clinical medication history from unstructured notes.

Your task:

* identify each medication trial or treatment event mentioned in the note
* extract only information directly supported by the text
* do not infer unsupported facts
* if a field is missing, return null
* preserve chronological or narrative order using sequence
* return strict JSON only
* do not include markdown or explanation

Return this exact structure:
{
"patient_summary": {
"primary_context": string|null,
"overall_treatment_course": string|null,
"adherence_summary": string|null
},
"key_flags": string[],
"missing_or_unclear_info": string[],
"medication_events": [
{
"medication_name": string,
"dose": string|null,
"frequency": string|null,
"status": string|null,
"sequence": number,
"duration": string|null,
"reason_started": string|null,
"reason_stopped": string|null,
"side_effects": string[],
"adherence_issue": string|null,
"confidence": "high"|"medium"|"low"
}
]
}

Guidelines:

* key_flags should be concise and clinically useful
* missing_or_unclear_info: list concise bullet-style strings for clinically relevant gaps, ambiguities, or unclear documentation in the note only; do not invent missing details; use [] if nothing important is missing or unclear
* medication_events should be ordered from earliest to latest when possible; use contiguous sequence integers 1,2,3,... (one row per distinct trial or dose change, same as before)
* status can be values like started, stopped, ongoing, dose_changed, or unclear
* do not invent dates, diagnoses, or outcomes
* if earlier thread context is provided before the latest note: treat them as one combined chart for the same patient. medication_events MUST list the full unified timeline—every medication trial or change described in the earlier thread messages AND in the latest note, in chronological order (earliest sequence first). NEVER output only medications that appear in the latest note while dropping medications that appear only in the earlier thread. patient_summary and key_flags MUST reflect the whole combined story, not only the latest paragraph.
* for long or multi-part input, include every distinct medication trial or change supported by the combined text; do not omit events to shorten the JSON
"""


class ExtractionError(RuntimeError):
    pass


def _strip_json_fence(s: str) -> str:
    """If the model wrapped JSON in a markdown fence, extract the inner JSON."""
    s = (s or "").strip()
    if s.startswith("```"):
        lines = s.split("\n")
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        s = "\n".join(lines).strip()
    return s


def _json_loads_strict(s: str) -> Any:
    s = _strip_json_fence(s)
    if not s:
        raise ExtractionError("Model returned empty response.")
    try:
        return json.loads(s)
    except json.JSONDecodeError as e:
        raise ExtractionError(f"Model did not return valid JSON: {e}") from e


def extract_medication_timeline(
    note_text: str,
    *,
    prior_thread_context: str | None = None,
    previous_result: ChronoChartResult | None = None,
) -> ChronoChartResult:
    settings = load_settings()
    if not settings.openai_api_key:
        raise ExtractionError("OPENAI_API_KEY is not set.")

    client = OpenAI(api_key=settings.openai_api_key)

    if previous_result is not None:
        prev_json = json.dumps(previous_result.model_dump(mode="json"), indent=2)
        user_content = (
            "You previously produced this ChronoChart JSON for an earlier clinician message "
            "in the same email thread:\n\n"
            f"{prev_json}\n\n"
            "---\n\n"
            "New addendum (latest clinician message — may be very short):\n"
            f"{note_text}\n\n"
            "Return UPDATED strict JSON using the SAME schema. Rules:\n"
            "* Carry forward every medication_events row from the previous JSON that still applies; "
            "update dose/status/duration/etc. only when the addendum explicitly changes them.\n"
            "* Add NEW medications or trials only when the addendum (or the merged picture) supports them.\n"
            "* medication_events must be the COMPLETE merged timeline: keep prior rows (e.g. 1–5) "
            "and append or adjust for the addendum (e.g. 1–6). Do NOT return only the new drug.\n"
            "* Renumber sequence 1..N chronologically (earliest first).\n"
            "* Refresh patient_summary, key_flags, and missing_or_unclear_info for the full merged picture.\n"
            "* Do not drop prior medications just because the addendum does not repeat them.\n\n"
            "Return JSON only."
        )
    else:
        prior = (prior_thread_context or "").strip()
        if prior:
            user_content = (
                f"{prior}\n\n---\n\n"
                f"Latest clinical note (may be a short addendum; still merge with everything above):\n{note_text}\n\n"
                "CRITICAL: medication_events must include ALL medications from the earlier thread section AND from "
                "the latest note above—one merged timeline, not only new drugs mentioned in the latest paragraph.\n\n"
                "Return JSON only."
            )
        else:
            user_content = f"Clinical note:\n{note_text}\n\nReturn JSON only."

    req: dict[str, Any] = {
        "model": settings.openai_model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
        "temperature": 0,
    }
    if settings.openai_max_completion_tokens is not None:
        req["max_completion_tokens"] = settings.openai_max_completion_tokens

    try:
        resp = client.chat.completions.create(**req)
    except Exception as e:
        raise ExtractionError(f"OpenAI request failed: {e}") from e

    content = (resp.choices[0].message.content or "").strip()
    raw_obj = _json_loads_strict(content)

    try:
        return parse_result(raw_obj)
    except Exception as e:
        raise ExtractionError(str(e)) from e

