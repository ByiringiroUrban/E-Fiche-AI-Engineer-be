from __future__ import annotations

from typing import Any

from sqlalchemy import select

from app.cache import cache_result
from app.db import SessionLocal
from app.models import ConsultationResult


def upsert_result(consultation_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    with SessionLocal() as db:
        existing = db.get(ConsultationResult, consultation_id)
        if existing is None:
            existing = ConsultationResult(
                consultation_id=consultation_id,
                status=payload.get("status", "queued"),
            )
            db.add(existing)

        for key, value in payload.items():
            if hasattr(existing, key):
                setattr(existing, key, value)

        db.commit()
        db.refresh(existing)
        result = serialize_result(existing)
        cache_result(consultation_id, result)
        return result


def get_result(consultation_id: int) -> dict[str, Any] | None:
    with SessionLocal() as db:
        obj = db.execute(
            select(ConsultationResult).where(
                ConsultationResult.consultation_id == consultation_id
            )
        ).scalar_one_or_none()
        if obj is None:
            return None
        return serialize_result(obj)


def serialize_result(obj: ConsultationResult) -> dict[str, Any]:
    return {
        "consultation_id": obj.consultation_id,
        "audio_file_path": obj.audio_file_path,
        "status": obj.status,
        "quality_status": obj.quality_status,
        "transcript": obj.transcript,
        "clinical_data": obj.clinical_data,
        "flags": obj.flags or [],
        "asr_provider_used": obj.asr_provider_used,
        "asr_candidates": obj.asr_candidates,
        "embedding_status": obj.embedding_status,
        "created_at": obj.created_at.isoformat() if obj.created_at else None,
        "updated_at": obj.updated_at.isoformat() if obj.updated_at else None,
    }

