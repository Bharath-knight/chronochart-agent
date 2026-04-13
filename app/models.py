from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator


class ConfidenceLevel(str, Enum):
    high = "high"
    medium = "medium"
    low = "low"


class PatientSummary(BaseModel):
    primary_context: str | None = None
    overall_treatment_course: str | None = None
    adherence_summary: str | None = None


class MedicationEvent(BaseModel):
    medication_name: str = Field(min_length=1)
    dose: str | None = None
    frequency: str | None = None
    status: str | None = None
    sequence: int
    duration: str | None = None
    reason_started: str | None = None
    reason_stopped: str | None = None
    side_effects: list[str] = Field(default_factory=list)
    adherence_issue: str | None = None
    confidence: ConfidenceLevel

    @field_validator("side_effects", mode="before")
    @classmethod
    def _coerce_side_effects(cls, v: Any) -> list[str]:
        if v is None:
            return []
        if isinstance(v, list):
            return [str(x).strip() for x in v if str(x).strip()]
        # tolerate a single string
        s = str(v).strip()
        return [s] if s else []


class ChronoChartResult(BaseModel):
    patient_summary: PatientSummary
    key_flags: list[str] = Field(default_factory=list)
    missing_or_unclear_info: list[str] = Field(default_factory=list)
    medication_events: list[MedicationEvent] = Field(default_factory=list)

    @field_validator("missing_or_unclear_info", mode="before")
    @classmethod
    def _coerce_missing_or_unclear(cls, v: Any) -> list[str]:
        if v is None:
            return []
        if isinstance(v, list):
            return [str(x).strip() for x in v if str(x).strip()]
        s = str(v).strip()
        return [s] if s else []

    def sorted_by_sequence(self) -> "ChronoChartResult":
        ordered = sorted(self.medication_events, key=lambda e: e.sequence)
        # Contiguous 1..N so timeline numbering matches clinical order even if the model used gaps.
        renumbered = [
            e.model_copy(update={"sequence": i}) for i, e in enumerate(ordered, start=1)
        ]
        return ChronoChartResult(
            patient_summary=self.patient_summary,
            key_flags=self.key_flags,
            missing_or_unclear_info=self.missing_or_unclear_info,
            medication_events=renumbered,
        )


def parse_result(obj: Any) -> ChronoChartResult:
    """
    Parse/validate a raw JSON object into ChronoChartResult.
    Raises ValueError with a clean message on schema mismatch.
    """
    try:
        return ChronoChartResult.model_validate(obj).sorted_by_sequence()
    except ValidationError as e:
        raise ValueError(f"Result schema validation failed: {e}") from e

