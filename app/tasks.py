from __future__ import annotations

import asyncio
import os
from datetime import datetime, timezone

from celery import Celery

from app.asr import pick_best_transcript, transcribe_with_local_asr, transcribe_with_secondary_asr
from app.env import load_environment
from app.extraction import extract_clinical_data
from app.quality import EXPECTED_FIELDS, assess_extraction_quality
from app.repository import upsert_result
from app.vector_hooks import save_transcript_embedding

load_environment()


celery_app = Celery(
    "clinical_tasks",
    broker=os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0"),
    backend=os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/0"),
)


@celery_app.task(name="process_consultation")
def process_consultation(audio_file_path: str, consultation_id: int) -> None:
    upsert_result(
        consultation_id,
        {
            "consultation_id": consultation_id,
            "audio_file_path": audio_file_path,
            "status": "processing",
            "flags": [],
            "started_at": datetime.now(timezone.utc).isoformat(),
            "embedding_status": "pending",
        }
    )

    primary = transcribe_with_local_asr(audio_file_path)
    secondary = transcribe_with_secondary_asr(audio_file_path)
    selected = pick_best_transcript(primary, secondary)
    transcript = selected.transcript

    extracted = asyncio.run(extract_clinical_data(transcript))
    quality_status, reasons = assess_extraction_quality(
        transcript=transcript,
        extracted=extracted,
        expected_fields=EXPECTED_FIELDS,
    )

    if quality_status == "complete":
        final_status = "complete"
    elif quality_status == "partial":
        final_status = "needs_review"
    else:
        final_status = "flagged"

    embedding_status = "pending"
    try:
        # Hook for semantic retrieval and similarity checks.
        # Replace stub with real embedding model in production.
        fake_embedding = [0.001] * 1536
        save_transcript_embedding(consultation_id=consultation_id, embedding=fake_embedding)
        embedding_status = "stored"
    except Exception:
        embedding_status = "failed"

    upsert_result(
        consultation_id,
        {
            "consultation_id": consultation_id,
            "audio_file_path": audio_file_path,
            "status": final_status,
            "quality_status": quality_status,
            "transcript": transcript,
            "asr_provider_used": selected.provider,
            "asr_candidates": [
                {"provider": primary.provider, "confidence": primary.confidence},
                {"provider": secondary.provider, "confidence": secondary.confidence},
            ],
            "clinical_data": extracted,
            "flags": reasons,
            "embedding_status": embedding_status,
            "finished_at": datetime.now(timezone.utc).isoformat(),
        },
    )

