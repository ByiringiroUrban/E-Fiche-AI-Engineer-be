from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class ASRResult:
    provider: str
    transcript: str
    confidence: float


def _read_stub_audio_text(audio_file_path: str) -> str:
    path = Path(audio_file_path)
    if path.suffix.lower() in {".txt"} and path.exists():
        return path.read_text(encoding="utf-8")
    # Stub fallback if real audio parsing is not configured.
    return (
        "Patient reports fever and headache for three days. "
        "Temperature is 38.6 C and blood pressure 120/80. "
        "Diagnosis possible malaria. Prescribed artemether-lumefantrine 80mg twice daily. "
        "Follow up in 3 days."
    )


def transcribe_with_local_asr(audio_file_path: str) -> ASRResult:
    text = _read_stub_audio_text(audio_file_path)
    confidence = 0.78 if "[inaudible]" in text.lower() else 0.9
    return ASRResult(provider="local_asr_stub", transcript=text, confidence=confidence)


def transcribe_with_secondary_asr(audio_file_path: str) -> ASRResult:
    text = _read_stub_audio_text(audio_file_path).replace("possible malaria", "malaria")
    confidence = 0.84
    return ASRResult(provider="secondary_asr_stub", transcript=text, confidence=confidence)


def pick_best_transcript(primary: ASRResult, secondary: ASRResult) -> ASRResult:
    # Penalize transcripts containing high uncertainty markers.
    def effective_confidence(result: ASRResult) -> float:
        penalty = 0.12 if "[inaudible]" in result.transcript.lower() else 0.0
        return result.confidence - penalty

    return primary if effective_confidence(primary) >= effective_confidence(secondary) else secondary

