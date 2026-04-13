from __future__ import annotations

from app.models import ChronoChartResult, MedicationEvent


def _not_stated(v: str | None) -> str:
    return v.strip() if isinstance(v, str) and v.strip() else "Not stated"


def _format_side_effects(e: MedicationEvent) -> str:
    if e.side_effects:
        return ", ".join(e.side_effects)
    return "None documented"


def format_result_email(result: ChronoChartResult) -> str:
    ps = result.patient_summary
    lines: list[str] = []

    lines.append("Clinical Summary")
    lines.append(f"Context: {_not_stated(ps.primary_context)}")
    lines.append(f"Course: {_not_stated(ps.overall_treatment_course)}")
    lines.append(f"Adherence: {_not_stated(ps.adherence_summary)}")
    lines.append("")

    lines.append("Key Flags")
    if result.key_flags:
        for flag in result.key_flags:
            flag_txt = (flag or "").strip()
            if flag_txt:
                lines.append(f"* {flag_txt}")
    else:
        lines.append("* None noted")
    lines.append("")

    lines.append("Missing / Unclear Info")
    if result.missing_or_unclear_info:
        for item in result.missing_or_unclear_info:
            t = (item or "").strip()
            if t:
                lines.append(f"* {t}")
    else:
        lines.append("No major missing or unclear information identified.")
    lines.append("")

    lines.append("Medication Timeline")
    if result.medication_events:
        names = ", ".join(e.medication_name for e in result.medication_events)
        lines.append(f"(Quick list — {len(result.medication_events)} entries: {names})")
        lines.append("")
    if not result.medication_events:
        lines.append("No medication events extracted.")
        return "\n".join(lines).rstrip() + "\n"

    for idx, e in enumerate(result.medication_events, start=1):
        lines.append(f"{idx}. {e.medication_name}")

        dose_freq = " / ".join(
            [x for x in [_not_stated(e.dose), _not_stated(e.frequency)] if x != "Not stated"]
        )
        lines.append(f"   Dose/Frequency: {dose_freq if dose_freq else 'Not stated'}")
        lines.append(f"   Status: {_not_stated(e.status)}")
        lines.append(f"   Duration: {_not_stated(e.duration)}")
        lines.append(f"   Reason stopped: {_not_stated(e.reason_stopped)}")
        lines.append(f"   Side effects: {_format_side_effects(e)}")
        lines.append(f"   Adherence: {_not_stated(e.adherence_issue)}")
        lines.append(f"   Confidence: {e.confidence.value}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"

