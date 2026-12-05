# 🔌 JOB SeArCh — API & Backend Reference

The **JOB SeArCh** backend service is a high-performance Python 3.12 FastAPI microservice providing live ATS scraping, custom career page parsing, telemetry logging, and local automation support.

- **Base URL (Local)**: `http://localhost:8000`
- **Interactive Documentation**: Swagger UI at `http://localhost:8000/docs`, ReDoc at `http://localhost:8000/redoc`
- **Rate Limiting**: Managed via `slowapi` based on client IP.
- **Authentication Limitation**: Sensitive endpoints (`/api/profile/status`, `/api/email/*`, `/api/scrape-url`, `/api/auto-apply`) enforce `Authorization: Bearer <token>` or `X-API-Key` when `API_AUTH_TOKEN` is configured; when unset (local single-user mode), endpoints remain open.

---

## 📑 Endpoints Overview

| Method | Endpoint | Rate Limit | Purpose |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | 60/min | System and scraper health telemetry |
| `POST` | `/api/score-jobs` | 20/min | Semantic cosine similarity + Groq/Gemini LLM fit scoring |
| `POST` | `/api/scrape-url` | 10/min | Live headless extraction from an arbitrary careers URL |
| `POST` | `/api/scrape-all` | 2/hour | Batch synchronization across Greenhouse, Lever, and Ashby boards |
| `POST` | `/api/auto-apply` | 5/min | Playwright stealth form pre-filler (human-in-the-loop, never submits) |
| `GET` | `/api/auto-apply/screenshot/{filename}` | 120/min (default) | Serves verification PNG screenshot from `apply_screenshots/` |
| `GET` | `/api/profile/status` | 30/min | Local candidate profile configuration status |
| `GET` | `/api/email/status` | 30/min | Email copilot configuration and unread notification counts |
| `POST` | `/api/email/scan` | 10/min | Scan inbox or run simulation for recruiter/job extraction |
| `GET` | `/api/email/notifications` | 60/min | Retrieve email copilot notifications |
| `GET` | `/api/email/jobs` | 60/min | Retrieve actionable jobs extracted from emails |
| `POST` | `/api/email/apply` | 10/min | Trigger Playwright auto-apply for an email-extracted job |

---

## 1. System Health Check

### `GET /api/health`
Returns system status, active version, and the operational readiness of scraper modules.

#### Response (`200 OK`)
```json
{
  "status": "healthy",
  "version": "1.0.0",
  "services": {
    "scraper": "online",
    "greenhouse": "ready",
    "lever": "ready",
    "ashby": "ready",
    "generic_crawler": "ready",
    "rate_limiter": "active"
  }
}
```

#### Example cURL
```bash
curl -X GET "http://localhost:8000/api/health"
```

---

## 2. Live Custom URL Scraper

### `POST /api/scrape-url`
Extracts structured job openings from an arbitrary company careers URL or job posting page. Automatically extracts job titles, salary bands, location, remote status, tags, and direct application links.

#### Request Body (`application/json`)
```json
{
  "url": "https://linear.app/careers",
  "max_jobs": 25
}
```

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `url` | `string` | **Yes** | Fully qualified URL of the target careers portal |
| `max_jobs` | `integer` | No | Maximum count of jobs to parse (default: 50) |

#### Response (`200 OK`)
```json
{
  "status": "success",
  "url": "https://linear.app/careers",
  "count": 2,
  "jobs": [
    {
      "title": "Senior Frontend Engineer",
      "company": "Linear",
      "location": "San Francisco, CA / Remote",
      "is_remote": true,
      "salary_min": 170000,
      "salary_max": 210000,
      "job_url": "https://jobs.ashbyhq.com/linear/1a2b3c",
      "description": "We are seeking a senior engineer to craft fast, responsive UI interfaces...",
      "tags": ["Frontend", "TypeScript", "React", "Live Scraped"],
      "source": "ashby",
      "posted_at": "2026-03-28"
    }
  ]
}
```

#### Error Responses
- **`400 Bad Request`**: URL is empty, missing, or malformed (< 4 characters).
  ```json
  {
    "detail": "A valid URL is required."
  }
  ```
- **`429 Too Many Requests`**: Rate limit exceeded (limit: 10 calls per minute).
- **`500 Internal Server Error`**: Target site inaccessible or scraper error.

#### Example cURL
```bash
curl -X POST "http://localhost:8000/api/scrape-url" \
  -H "Content-Type: application/json" \
  -d '{"url": "https://boards.greenhouse.io/figma", "max_jobs": 15}'
```

---

## 3. Batch Board Synchronization

### `POST /api/scrape-all`
Initiates a batch synchronization across all configured ATS targets (Greenhouse, Lever, Ashby) defined in `backend/config.py`.

#### Response (`200 OK`)
```json
{
  "status": "success",
  "scraped_count": 84,
  "sources": ["greenhouse", "lever", "ashby"],
  "jobs": [...]
}
```

---

## 4. Semantic & LLM Job Scoring

### `POST /api/score-jobs` (20/min)
Computes 768-dim embeddings (`embeddings.py`, configurable via `EMBEDDING_PROVIDER=gemini|fastembed|lightweight|auto` with `gemini-embedding-2` truncated via `output_dimensionality=768`, falling back to MD5-trigram `_compute_lightweight_vector` in `auto` mode when `RENDER=true` without `GEMINI_API_KEY`) and runs `scorer.batch_score_jobs` (up to `max_to_score` capped at 15, bounded concurrency) using Groq (`qwen/qwen3.8-27b`) / Gemini (`gemini-3.5-flash-lite`).

---

## 5. Auto-Apply & Candidate Profile Endpoints

### `POST /api/auto-apply` (5/min)
Launches a local Playwright Chromium browser via `auto_applier.engine.run_auto_apply`, detects the ATS type, fills fields from `candidate_profile.yaml`, and captures a verification screenshot without clicking Submit. *(Note: Playwright Chromium is intended for local desktop/Docker execution rather than 512MB Render Free.)*

### `GET /api/profile/status` (30/min)
Returns whether `candidate_profile.yaml` is configured along with `fields_filled` and `total_fields`.

---

## 🏗️ Data Model Specifications

### `ScrapedJob` (Python Dataclass)
```python
@dataclass
class ScrapedJob:
    title: str
    company: str
    location: str
    is_remote: bool
    description: str
    job_url: str
    source: str          # "greenhouse" | "lever" | "ashby" | "custom_url"
    salary_min: int = 0
    salary_max: int = 0
    tags: list[str] = field(default_factory=list)
    posted_at: str = ""
```
