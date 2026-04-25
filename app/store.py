from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).resolve().parents[2]
RESULTS_DIR = BASE_DIR / "data" / "results"
UPLOADS_DIR = BASE_DIR / "data" / "uploads"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)


def _result_path(consultation_id: int) -> Path:
    return RESULTS_DIR / f"{consultation_id}.json"


def save_result(consultation_id: int, payload: dict[str, Any]) -> None:
    payload["updated_at"] = datetime.now(timezone.utc).isoformat()
    _result_path(consultation_id).write_text(
        json.dumps(payload, ensure_ascii=True, indent=2), encoding="utf-8"
    )


def load_result(consultation_id: int) -> dict[str, Any] | None:
    path = _result_path(consultation_id)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))

