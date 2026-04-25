from __future__ import annotations

import os

from sqlalchemy import text

from app.db import SessionLocal
from app.env import load_environment

load_environment()


PGVECTOR_ENABLED = os.getenv("PGVECTOR_ENABLED", "0") == "1"


def ensure_vector_schema() -> None:
    """
    pgvector hook point:
    - Enables extension (if available)
    - Creates embeddings table linked to consultation_id
    This is intentionally optional so local dev works without pgvector.
    """
    if not PGVECTOR_ENABLED:
        return

    with SessionLocal() as db:
        db.execute(text("CREATE EXTENSION IF NOT EXISTS vector;"))
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS consultation_embeddings (
                    consultation_id INTEGER PRIMARY KEY REFERENCES consultation_results(consultation_id) ON DELETE CASCADE,
                    transcript_embedding vector(1536),
                    updated_at TIMESTAMPTZ DEFAULT NOW()
                );
                """
            )
        )
        db.commit()


def save_transcript_embedding(consultation_id: int, embedding: list[float]) -> None:
    if not PGVECTOR_ENABLED:
        return

    with SessionLocal() as db:
        db.execute(
            text(
                """
                INSERT INTO consultation_embeddings (consultation_id, transcript_embedding, updated_at)
                VALUES (:consultation_id, :embedding, NOW())
                ON CONFLICT (consultation_id)
                DO UPDATE SET transcript_embedding = :embedding, updated_at = NOW();
                """
            ),
            {
                "consultation_id": consultation_id,
                "embedding": embedding,
            },
        )
        db.commit()

