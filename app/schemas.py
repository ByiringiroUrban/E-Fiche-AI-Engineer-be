from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ProcessResponse(BaseModel):
    consultation_id: int
    status: str
    message: str


class ProcessByPathRequest(BaseModel):
    audio_file_path: str = Field(
        ...,
        description="Absolute or project-local path to a pre-existing audio/text file.",
        examples=["C:/data/consultation_10.wav", "sample.txt"],
    )


class ConsultationResultResponse(BaseModel):
    consultation_id: int
    status: str
    quality_status: str | None = None
    transcript: str | None = None
    clinical_data: dict[str, Any] | None = None
    flags: list[str] = Field(default_factory=list)
    asr_provider_used: str | None = None
    asr_candidates: list[dict[str, Any]] | None = None
    embedding_status: str | None = None


class ConsultationCorrectionRequest(BaseModel):
    """
    Human reviewer correction after async processing.
    Default status `complete` marks the case as ready after manual validation.
    """

    clinical_data: dict[str, Any] = Field(
        ...,
        description="Replaces stored structured extraction with corrected JSON.",
    )
    status: str = Field(
        default="complete",
        description="Post-review workflow status, typically `complete` after human fix.",
    )
    flags: list[str] = Field(
        default_factory=list,
        description="Replaces result flags. Use an empty list to clear automated flags after review.",
    )

