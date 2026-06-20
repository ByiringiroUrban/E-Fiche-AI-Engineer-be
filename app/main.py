from __future__ import annotations

import os
import shutil
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from app.cache import get_cached_result
from app.db import get_engine, init_db
from app.repository import get_result, upsert_result
from app.schemas import (
    ConsultationCorrectionRequest,
    ConsultationResultResponse,
    ProcessByPathRequest,
    ProcessResponse,
)
from app.store import UPLOADS_DIR
from app.tasks import process_consultation
from app.vector_hooks import ensure_vector_schema


app = FastAPI(title="Clinical Transcription QC Backend")

cors_origins_raw = os.getenv("CORS_ALLOW_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
cors_origins = [origin.strip() for origin in cors_origins_raw.split(",") if origin.strip()]
allow_all_origins = "*" in cors_origins

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if allow_all_origins else cors_origins,
    # Credentials cannot be enabled when using wildcard origin.
    allow_credentials=not allow_all_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    get_engine()  # Establish and verify the DB connection (with retry) before any ORM work.
    init_db()
    ensure_vector_schema()


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.post("/consultations/{consultation_id}/process", response_model=ProcessResponse)
async def enqueue_consultation_processing(
    consultation_id: int,
    audio_file_path: str | None = Form(default=None),
    audio_file: UploadFile | None = File(default=None),
) -> ProcessResponse:
    if not audio_file_path and not audio_file:
        raise HTTPException(status_code=400, detail="Provide audio_file_path or audio_file.")

    resolved_audio_path: str
    if audio_file is not None:
        suffix = Path(audio_file.filename or "upload.wav").suffix or ".wav"
        target_path = UPLOADS_DIR / f"consultation_{consultation_id}{suffix}"
        with target_path.open("wb") as out_f:
            shutil.copyfileobj(audio_file.file, out_f)
        resolved_audio_path = str(target_path)
    else:
        path = Path(audio_file_path or "")
        if not path.exists():
            raise HTTPException(status_code=404, detail="audio_file_path does not exist.")
        resolved_audio_path = str(path)

    upsert_result(
        consultation_id,
        {
            "consultation_id": consultation_id,
            "status": "queued",
            "transcript": None,
            "clinical_data": None,
            "flags": [],
        },
    )

    process_consultation.delay(resolved_audio_path, consultation_id)
    return ProcessResponse(
        consultation_id=consultation_id,
        status="queued",
        message="Consultation processing task enqueued.",
    )


@app.post("/consultations/{consultation_id}/process/by-path", response_model=ProcessResponse)
def enqueue_by_path(consultation_id: int, payload: ProcessByPathRequest) -> ProcessResponse:
    path = Path(payload.audio_file_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="audio_file_path does not exist.")

    upsert_result(
        consultation_id,
        {
            "consultation_id": consultation_id,
            "status": "queued",
            "transcript": None,
            "clinical_data": None,
            "flags": [],
        },
    )
    process_consultation.delay(str(path), consultation_id)
    return ProcessResponse(
        consultation_id=consultation_id,
        status="queued",
        message="Consultation processing task enqueued via JSON path endpoint.",
    )


@app.get("/consultations/{consultation_id}/result", response_model=ConsultationResultResponse)
def get_consultation_result(consultation_id: int) -> ConsultationResultResponse:
    result = get_cached_result(consultation_id)
    if not result:
        result = get_result(consultation_id)
    if not result:
        raise HTTPException(status_code=404, detail="Consultation result not found.")
    return ConsultationResultResponse.model_validate(result)


@app.patch("/consultations/{consultation_id}/result", response_model=ConsultationResultResponse)
def apply_consultation_corrections(
    consultation_id: int,
    payload: ConsultationCorrectionRequest,
) -> ConsultationResultResponse:
    existing = get_result(consultation_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Consultation result not found.")

    updated = upsert_result(
        consultation_id,
        {
            "clinical_data": payload.clinical_data,
            "status": payload.status,
            "flags": payload.flags,
        },
    )
    return ConsultationResultResponse.model_validate(updated)

