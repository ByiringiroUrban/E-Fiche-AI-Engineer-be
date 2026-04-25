from __future__ import annotations

import re
from typing import Any


EXPECTED_FIELDS = [
    "chief_complaint",
    "vital_signs",
    "diagnosis",
    "medications",
    "follow_up",
]

KNOWN_MEDICATIONS = {
    "paracetamol",
    "amoxicillin",
    "ibuprofen",
    "metronidazole",
    "artemether-lumefantrine",
    "oral rehydration salts",
}

UNCERTAIN_MARKERS = [
    "[inaudible]",
    "[unclear]",
    "???",
    "not sure",
]

DOSAGE_PATTERN = re.compile(r"(\d+(?:\.\d+)?)\s*(mg|g|ml)", re.IGNORECASE)


def assess_transcription_quality(transcript: str) -> tuple[float, list[str]]:
    reasons: list[str] = []
    text = transcript.strip().lower()
    if not text:
        return 0.0, ["Empty transcript."]

    token_count = len(text.split())
    score = 1.0

    if token_count < 20:
        score -= 0.35
        reasons.append("Transcript is too short for a full clinical consultation.")

    marker_hits = sum(1 for marker in UNCERTAIN_MARKERS if marker in text)
    if marker_hits:
        score -= min(0.4, marker_hits * 0.15)
        reasons.append("Transcript contains uncertain/inaudible segments.")

    if "blood pressure" not in text and "bp" not in text and "temperature" not in text:
        score -= 0.15
        reasons.append("No obvious vital-sign content detected in transcript.")

    return max(0.0, round(score, 3)), reasons


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        v = value.strip().lower()
        return v in {"", "unknown", "n/a", "not provided", "none", "null"}
    if isinstance(value, list):
        return len(value) == 0
    if isinstance(value, dict):
        return len(value) == 0
    return False


def _extract_medication_names(medications_value: Any) -> list[str]:
    names: list[str] = []
    if isinstance(medications_value, list):
        for med in medications_value:
            if isinstance(med, str):
                names.append(med.lower())
            elif isinstance(med, dict) and isinstance(med.get("name"), str):
                names.append(med["name"].lower())
    elif isinstance(medications_value, str):
        names.extend([m.strip().lower() for m in medications_value.split(",") if m.strip()])
    return names


def assess_extraction_quality(
    transcript: str,
    extracted: dict,
    expected_fields: list[str],
) -> tuple[str, list[str]]:
    """
    Returns (status, reasons) where status is one of:
    'complete', 'partial', 'insufficient', 'dangerous'
    and reasons is a list of human-readable explanations.
    """
    reasons: list[str] = []
    lowered_transcript = transcript.lower()
    missing_fields: list[str] = []

    for field in expected_fields:
        if field not in extracted or _is_missing(extracted.get(field)):
            missing_fields.append(field)

    if missing_fields:
        reasons.append(f"Missing or empty fields: {', '.join(missing_fields)}.")

    populated_ratio = 1.0 - (len(missing_fields) / max(len(expected_fields), 1))

    # Distinguish poor transcript from model uncertainty.
    tx_score, tx_reasons = assess_transcription_quality(transcript)
    reasons.extend(tx_reasons)

    if tx_score < 0.4:
        return "insufficient", reasons

    # Clinical safety heuristic 1: unrecognized medication names.
    meds = _extract_medication_names(extracted.get("medications"))
    unknown_meds = [m for m in meds if not any(k in m for k in KNOWN_MEDICATIONS)]
    if unknown_meds:
        reasons.append(f"Unknown medication(s) not in formulary: {', '.join(unknown_meds)}.")
        return "dangerous", reasons

    # Clinical safety heuristic 2: suspicious dosage values.
    dosages = DOSAGE_PATTERN.findall(str(extracted.get("medications", "")))
    for amount_raw, unit in dosages:
        amount = float(amount_raw)
        if unit.lower() == "g" and amount > 2:
            reasons.append(f"Suspicious high dosage detected: {amount}{unit}.")
            return "dangerous", reasons
        if unit.lower() == "mg" and amount > 4000:
            reasons.append(f"Suspicious high dosage detected: {amount}{unit}.")
            return "dangerous", reasons

    # Clinical safety heuristic 3: contradiction between transcript and diagnosis.
    diagnosis = str(extracted.get("diagnosis", "")).lower()
    if "no fever" in lowered_transcript and "fever" in diagnosis:
        reasons.append("Diagnosis contradicts transcript symptom statement.")
        return "dangerous", reasons

    if populated_ratio >= 0.95:
        return "complete", reasons if reasons else ["Extraction is complete."]

    if populated_ratio >= 0.6:
        return "partial", reasons

    return "insufficient", reasons

