from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class ConsultationResult(Base):
    __tablename__ = "consultation_results"

    consultation_id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    audio_file_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), index=True)
    quality_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    transcript: Mapped[str | None] = mapped_column(Text, nullable=True)
    clinical_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    flags: Mapped[list] = mapped_column(JSONB, default=list)
    asr_provider_used: Mapped[str | None] = mapped_column(String(128), nullable=True)
    asr_candidates: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    embedding_status: Mapped[str] = mapped_column(String(32), default="pending")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

