# Clinical Transcription QC Backend

**Submission checklist (stub vs OpenAI, quality-gate tests, architecture diagram, limitations):** see the repository root [README.md](../README.md).

Backend for the eFiche challenge (backend scope only), built with:
- FastAPI
- Celery + Redis
- PostgreSQL
- Optional pgvector hook

This service accepts a consultation audio input, runs async processing, applies a quality gate, and returns a safe status:
- `complete`
- `needs_review`
- `flagged`

## Data Flow (Backend)

1. `POST /consultations/{consultation_id}/process` or `POST /consultations/{consultation_id}/process/by-path`
2. API stores initial queued state in PostgreSQL
3. Celery task runs:
   - ASR provider A + provider B (currently stubbed deterministically)
   - best transcript selection
   - structured extraction (OpenAI or stub mode)
   - quality gate evaluation via `assess_extraction_quality(...)`
   - final status mapping and flags
   - persistence to PostgreSQL + Redis cache
4. Client polls `GET /consultations/{consultation_id}/result`

## Requirements

- Python 3.10+
- PostgreSQL (local or remote)
- Redis (local or remote)
- Optional: pgvector extension

## Local Setup (Windows PowerShell)

### 1) Prepare backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

### 2) Configure `.env`

Recommended values:
- `OPENAI_STUB_MODE=1` for local test without OpenAI API usage
- `OPENAI_API_KEY=` 
- `OPENAI_ASR_MODEL=whisper-1` (used when `OPENAI_STUB_MODE=0`)
- `DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/clinical_qc`
- `CELERY_BROKER_URL=redis://localhost:6379/0`
- `CELERY_RESULT_BACKEND=redis://localhost:6379/0`
- `REDIS_URL=redis://localhost:6379/1`
- `PGVECTOR_ENABLED=0` 

If you want real OpenAI behavior (non-stub transcription + extraction), set:
- `OPENAI_STUB_MODE=0`
- `OPENAI_API_KEY=<your_key>`
- restart both worker and API after saving `.env`


### 3) Start worker and API

Terminal A (worker):
```powershell
cd backend
.venv\Scripts\activate
celery -A app.tasks.celery_app worker --loglevel=info --pool=solo
```

Terminal B (API):
```powershell
cd backend
.venv\Scripts\activate
uvicorn app.main:app --reload --port 8000
```


### 1) Health Check

- **Method/Path:** `GET /health`
- **Purpose:** quick service liveness check
- **Expected 200 response:**
```json
{
  "ok": true
}
```

### 2) Enqueue Processing (Upload or Path Form)

- **Method/Path:** `POST /consultations/{consultation_id}/process`
- **Content-Type:** `multipart/form-data`
- **Inputs (at least one required):**
  - `audio_file` (binary upload), or
  - `audio_file_path` (string path on server machine)

- **Example success response (200):**
```json
{
  "consultation_id": 101,
  "status": "queued",
  "message": "Consultation processing task enqueued."
}
```

- **Common validation errors:**
  - `400` when neither `audio_file` nor `audio_file_path` is provided
  - `404` when provided `audio_file_path` does not exist

### 3) Enqueue Processing (JSON by Path)

- **Method/Path:** `POST /consultations/{consultation_id}/process/by-path`
- **Content-Type:** `application/json`
- **Body:**
```json
{
  "audio_file_path": "D:/path/to/audio.wav"
}
```

- **Example success response (200):**
```json
{
  "consultation_id": 102,
  "status": "queued",
  "message": "Consultation processing task enqueued via JSON path endpoint."
}
```

- **Common error:**
  - `404` when `audio_file_path` does not exist

### 4) Get Processing Result

- **Method/Path:** `GET /consultations/{consultation_id}/result`
- **Purpose:** retrieve async processing output for UI polling

- **Example response (200):**
```json
{
  "consultation_id": 102,
  "status": "needs_review",
  "transcript": "Patient reports fever and headache ...",
  "clinical_data": {
    "chief_complaint": "fever and headache",
    "vital_signs": {
      "temperature": "38.6 C",
      "blood_pressure": null
    },
    "diagnosis": null,
    "medications": [],
    "follow_up": null
  },
  "flags": [
    "Missing required field: diagnosis",
    "Medication extraction incomplete"
  ]
}
```

- **Not found (404):**
```json
{
  "detail": "Consultation result not found."
}
```

### 5) Apply Human Corrections (Persist Reviewer Edits)

- **Method/Path:** `PATCH /consultations/{consultation_id}/result`
- **Content-Type:** `application/json`
- **Purpose:** replace `clinical_data`, set post-review `status`, and replace `flags` (for example after a nurse corrects JSON in the review UI)
- **Body:**
```json
{
  "clinical_data": {
    "chief_complaint": "fever and headache",
    "vital_signs": { "temperature": "38.0 C", "blood_pressure": "120/80" },
    "diagnosis": "uncomplicated malaria",
    "medications": [
      { "name": "artemether-lumefantrine", "dose": "1 tab", "frequency": "twice daily" }
    ],
    "follow_up": "Return in 3 days if not improved."
  },
  "status": "complete",
  "flags": ["Manually reviewed: structured data saved from review console."]
}
```

- **Defaults:** `status` defaults to `complete` if omitted; `flags` defaults to `[]` if omitted
- **Not found (404):** when no row exists for that `consultation_id`

## Quality Gate Status Mapping

`assess_extraction_quality(...)` returns one of:
- `complete`
- `partial`
- `insufficient`
- `dangerous`

Mapped API status:
- `complete` -> `complete`
- `partial` -> `needs_review`
- `insufficient` -> `flagged`
- `dangerous` -> `flagged`

Flags are returned as human-readable reasons in the `flags` array.

## Backend-Only Testing Script (Swagger)

1. Call `POST /consultations/{id}/process/by-path` with a valid local audio path
2. Immediately call `GET /consultations/{id}/result` (likely `queued`/`processing`)
3. Poll `GET /consultations/{id}/result` every 2-3 seconds
4. Confirm final status is one of `complete`, `needs_review`, `flagged`
5. Confirm `flags` is present and explains detected issues

## Postman Quick Examples (Scenario Style)

Use base URL:
- `http://127.0.0.1:8000`

Create/Enqueue a Consultation by Path  
POST `/consultations/101/process/by-path`
```json
{
  "audio_file_path": "D:/New Downloads/E-Fiche-AI-Enginner/backend/uploads/sample.wav"
}
```

Create/Enqueue a Consultation by Upload  
POST `/consultations/101/process`  
Form-data:
- `audio_file`: (select a `.wav`/audio file), or
- `audio_file_path`: `D:/New Downloads/E-Fiche-AI-Enginner/backend/uploads/sample.wav`

Get Consultation Result by ID  
GET `/consultations/101/result`

Health Check  
GET `/health`

Expected final statuses in result:
- `complete`
- `needs_review`
- `flagged`

Example result response:
```json
{
  "consultation_id": 101,
  "status": "needs_review",
  "transcript": "Patient reports fever and headache ...",
  "clinical_data": {
    "chief_complaint": "fever and headache",
    "vital_signs": {
      "temperature": "38.6 C",
      "blood_pressure": null
    },
    "diagnosis": null,
    "medications": [],
    "follow_up": null
  },
  "flags": [
    "Missing required field: diagnosis"
  ]
}
```

### 2-Minute Test Order (Reviewer Friendly)

1. Run `GET /health` -> expect:
```json
{
  "ok": true
}
```

2. Run `POST /consultations/101/process/by-path` with:
```json
{
  "audio_file_path": "D:/New Downloads/E-Fiche-AI-Enginner/backend/uploads/sample.wav"
}
```
Expect:
```json
{
  "consultation_id": 101,
  "status": "queued",
  "message": "Consultation processing task enqueued via JSON path endpoint."
}
```

3. Run `GET /consultations/101/result` immediately  
Expected interim status: `queued` or `processing`

4. Re-run `GET /consultations/101/result` every 2-3 seconds  
Expected final status: `complete` or `needs_review` or `flagged`

5. Validate response contains:
- `status`
- `transcript`
- `clinical_data`
- `flags` (human-readable reasons)

## Optional pgvector

Set `PGVECTOR_ENABLED=1`,

```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

When enabled, transcript embedding records are stored in `consultation_embeddings`.

## Known Limitations

- ASR providers are currently stubbed for deterministic local testing.
- Embedding vector currently uses placeholder values (hook-ready, not production embedding).
- No authentication/RBAC in this backend challenge scope.

