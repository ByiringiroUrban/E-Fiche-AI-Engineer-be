from __future__ import annotations

import json
import os
from typing import Any

from openai import AsyncOpenAI

from app.env import load_environment

load_environment()


OPENAI_STUB_MODE = os.getenv("OPENAI_STUB_MODE", "1") == "1"
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")


def _stub_extract(transcript: str) -> dict[str, Any]:
    t = transcript.lower()
    return {
        "chief_complaint": "fever and headache" if "fever" in t else "not provided",
        "vital_signs": {
            "temperature": "38.6 C" if "38.6" in t else None,
            "blood_pressure": "120/80" if "120/80" in t else None,
        },
        "diagnosis": "malaria" if "malaria" in t else None,
        "medications": [
            {"name": "artemether-lumefantrine", "dose": "80mg", "frequency": "twice daily"}
        ]
        if "artemether-lumefantrine" in t
        else [],
        "follow_up": "Follow up in 3 days." if "follow up" in t else None,
    }


async def extract_clinical_data(transcript: str) -> dict[str, Any]:
    if OPENAI_STUB_MODE:
        return _stub_extract(transcript)

    client = AsyncOpenAI(api_key=os.environ["OPENAI_API_KEY"])
    response = await client.chat.completions.create(
        model=OPENAI_MODEL,
        messages=[
            {
                "role": "system",
                "content": (
                    "Extract structured clinical data from the consultation transcript. "
                    "Return strict JSON with keys: chief_complaint, vital_signs, diagnosis, "
                    "medications, follow_up."
                ),
            },
            {"role": "user", "content": transcript},
        ],
        response_format={"type": "json_object"},
    )
    return json.loads(response.choices[0].message.content)

