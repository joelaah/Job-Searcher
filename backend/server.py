"""
JOB SeArCh — FastAPI Backend Server
Provides REST endpoints for live job scraping, custom URL crawling,
auto-apply engine, and zero-knowledge local client automation support.
"""

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, HttpUrl
from typing import List, Optional
import hmac
import math
import uvicorn
import os
import asyncio

from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from config import Config
from scraper import scrape_custom_url, scrape_all_sources, ScrapedJob, is_safe_url
import embeddings
import scorer

# Initialize Limiter keyed by client IP address
limiter = Limiter(key_func=get_remote_address, default_limits=["120/minute"])

app = FastAPI(
    title="JOB SeArCh Engine API",
    description="High-performance backend for live job crawling, matching, and application automation.",
    version="2.0.0",
)

# Attach limiter to FastAPI state and register exception handler
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

# Explicit trusted origins for Flutter Web & local clients (prevents cross-origin attacks)
ALLOWED_ORIGINS = [
    "https://joelaah.github.io",
    "http://localhost:5000",
    "http://127.0.0.1:5000",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
]
_extra_origins = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "").split(",")
    if origin.strip()
]
ALLOWED_ORIGINS.extend(_extra_origins)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


class ScrapeUrlRequest(BaseModel):
    url: str
    max_jobs: Optional[int] = 50


class AutoApplyRequest(BaseModel):
    job_url: str
    job_title: Optional[str] = ""
    job_company: Optional[str] = ""
    job_description: Optional[str] = ""
    resume_text: Optional[str] = ""
    headless: Optional[bool] = True


class HealthResponse(BaseModel):
    status: str
    version: str
    services: dict


class ScoreJobItem(BaseModel):
    id: str
    title: str
    company: Optional[str] = ""
    description: Optional[str] = ""


class ScoreJobsRequest(BaseModel):
    resume_text: Optional[str] = ""
    jobs: List[ScoreJobItem]
    max_to_score: Optional[int] = 5


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Compute cosine similarity safely, returning 0.0 for empty or zero-norm vectors."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    sim = dot / (norm_a * norm_b)
    if math.isnan(sim) or math.isinf(sim):
        return 0.0
    return max(-1.0, min(1.0, float(sim)))


def _build_resume_from_profile() -> str:
    """Build a concise fallback resume string from local candidate_profile.yaml."""
    try:
        from candidate_profile import load_profile
        profile = load_profile()
    except Exception:
        return ""

    parts: list[str] = []
    if profile.full_name or profile.current_title:
        header = " - ".join(p for p in (profile.full_name, profile.current_title) if p)
        if profile.current_company:
            header += f" at {profile.current_company}"
        parts.append(header)
    if profile.location:
        parts.append(f"Location: {profile.location}")
    if profile.preferences.years_of_experience:
        parts.append(f"Experience: {profile.preferences.years_of_experience} years")
    if profile.default_cover_letter:
        parts.append(profile.default_cover_letter)
    if profile.education:
        edu_entries = [
            ", ".join(x for x in (e.degree, e.school, e.graduation_year) if x)
            for e in profile.education
            if any((e.degree, e.school, e.graduation_year))
        ]
        if edu_entries:
            parts.append(f"Education: {'; '.join(edu_entries)}")
    for key in ("greatest_strength", "why_interested"):
        val = profile.custom_answers.get(key)
        if val:
            parts.append(val)
    return "\n".join(p.strip() for p in parts if p and p.strip())


def _get_configured_api_token() -> str:
    """Return configured API_AUTH_TOKEN from environment or Config (empty disables auth)."""
    env_val = os.getenv("API_AUTH_TOKEN")
    if env_val is not None:
        return env_val.strip()
    return (Config.API_AUTH_TOKEN or "").strip()


def require_api_auth(request: Request) -> None:
    """Enforce Bearer or X-API-Key auth on sensitive endpoints when API_AUTH_TOKEN is set."""
    if request.method == "OPTIONS" or request.url.path in ("/health", "/api/health"):
        return

    expected = _get_configured_api_token()
    if not expected:
        return

    provided = (request.headers.get("x-api-key") or "").strip()
    if not provided:
        auth_header = (request.headers.get("authorization") or "").strip()
        if auth_header.lower().startswith("bearer "):
            provided = auth_header[7:].strip()

    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing API authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def _validate_public_url(
    raw_url: str | None,
    min_len: int = 4,
    empty_detail: str = "A valid URL is required.",
) -> str:
    """Normalize and validate that a user-supplied URL is safe against SSRF."""
    clean_url = raw_url.strip() if raw_url else ""
    if not clean_url or len(clean_url) < min_len:
        raise HTTPException(status_code=400, detail=empty_detail)

    if not is_safe_url(clean_url):
        raise HTTPException(
            status_code=400,
            detail="Restricted or invalid target URL. Only public HTTP/HTTPS URLs are allowed (SSRF protection).",
        )
    return clean_url


@app.get("/api/health")
@limiter.limit("60/minute")
def health_check(request: Request):
    return {
        "status": "healthy",
        "version": "2.0.0",
        "services": {
            "scraper": "online",
            "greenhouse": "ready",
            "lever": "ready",
            "ashby": "ready",
            "generic_crawler": "ready",
            "auto_apply": "ready",
            "embeddings": "ready",
            "llm_scorer": "ready",
            "rate_limiter": "active",
        },
    }


@app.post("/api/score-jobs", dependencies=[Depends(require_api_auth)])
@limiter.limit("20/minute")
def api_score_jobs(request: Request, payload: ScoreJobsRequest):
    """Score scraped jobs using semantic embeddings + Groq/Gemini LLM analysis."""
    resume_text = (payload.resume_text or "").strip()
    if not resume_text:
        resume_text = _build_resume_from_profile()
    if not resume_text:
        raise HTTPException(
            status_code=400,
            detail="resume_text is required when no local candidate profile is configured.",
        )

    raw_max = payload.max_to_score if payload.max_to_score is not None else 5
    max_to_score = max(0, min(15, int(raw_max)))

    if not payload.jobs:
        return {
            "results": [],
            "scoring_mode": "llm_plus_embeddings",
        }

    job_texts = [
        embeddings.format_job_for_embedding(
            title=j.title,
            company=j.company or "",
            description=j.description or "",
        )
        for j in payload.jobs
    ]

    similarities: list[float] = [0.5] * len(payload.jobs)
    try:
        resume_vec = embeddings.embed_resume(resume_text)
        job_vecs = embeddings.generate_embeddings_batch(job_texts)
        if (
            isinstance(resume_vec, list)
            and isinstance(job_vecs, list)
            and len(job_vecs) == len(payload.jobs)
        ):
            similarities = [
                _cosine_similarity(resume_vec, jvec) if isinstance(jvec, list) else 0.5
                for jvec in job_vecs
            ]
    except Exception as e:
        print(f"[ScoreJobs] Embedding generation failed, using 0.5 fallback similarity: {e}")
        similarities = [0.5] * len(payload.jobs)

    job_dicts = [
        {
            "id": j.id,
            "title": j.title,
            "company": j.company or "",
            "description": j.description or "",
            "similarity": sim,
        }
        for j, sim in zip(payload.jobs, similarities)
    ]
    job_dicts.sort(key=lambda item: item["similarity"], reverse=True)

    scored = scorer.batch_score_jobs(
        resume_text=resume_text,
        jobs=job_dicts,
        max_to_score=max_to_score,
    )

    results = [
        {
            "id": item.get("id", ""),
            "match_score": max(0, min(100, int(item.get("match_score", 0)))),
            "cosine_similarity": round(float(item.get("similarity", 0.5)), 4),
            "why_it_fits": list(item.get("why_it_fits") or []),
            "skill_gaps": list(item.get("skill_gaps") or []),
            "tailored_pitch": str(item.get("tailored_pitch") or ""),
            "recruiter_message": str(item.get("recruiter_message") or ""),
        }
        for item in scored
    ]

    provider = embeddings.get_embedding_provider()
    scoring_mode = (
        "llm_plus_lightweight_similarity"
        if provider == "lightweight"
        or (
            provider == "auto"
            and embeddings._is_low_ram_cloud()
            and embeddings._get_gemini_client() is None
        )
        else "llm_plus_embeddings"
    )

    return {
        "results": results,
        "scoring_mode": scoring_mode,
    }


@app.post("/api/scrape-url", dependencies=[Depends(require_api_auth)])
@limiter.limit("10/minute")
def api_scrape_url(request: Request, payload: ScrapeUrlRequest):
    clean_url = _validate_public_url(payload.url, min_len=4, empty_detail="A valid URL is required.")

    max_jobs = max(1, min(200, int(payload.max_jobs if payload.max_jobs is not None else 50)))

    try:
        jobs: List[ScrapedJob] = scrape_custom_url(
            url=clean_url, max_jobs=max_jobs
        )
        return {
            "status": "success",
            "url": clean_url,
            "count": len(jobs),
            "jobs": [j.to_dict() for j in jobs],
        }
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Failed to scrape URL: {str(e)}"
        )


@app.post("/api/scrape-all", dependencies=[Depends(require_api_auth)])
@limiter.limit("2/hour")
def api_scrape_all(request: Request):
    try:
        jobs = scrape_all_sources()
        return {
            "status": "success",
            "count": len(jobs),
            "jobs": [j.to_dict() for j in jobs[:100]],
        }
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Failed to run master scrape: {str(e)}"
        )


# ═══════════════════════════════════════════════════
# Auto-Apply Engine Endpoints
# ═══════════════════════════════════════════════════


@app.post("/api/auto-apply", dependencies=[Depends(require_api_auth)])
@limiter.limit("5/minute")
def api_auto_apply(request: Request, payload: AutoApplyRequest):
    """
    🚀 Auto-Apply Engine
    
    Launches a Playwright stealth browser, detects the ATS type,
    fills the application form with the candidate profile, and
    returns a structured result with a verification screenshot.
    
    DOES NOT SUBMIT — the user always reviews first.
    """
    clean_url = _validate_public_url(
        payload.job_url, min_len=10, empty_detail="A valid job URL is required."
    )

    try:
        from auto_applier.engine import run_auto_apply, detect_ats_type

        result = run_auto_apply(
            job_url=clean_url,
            job_title=payload.job_title or "",
            job_company=payload.job_company or "",
            job_description=payload.job_description or "",
            resume_text=payload.resume_text or "",
            headless=payload.headless if payload.headless is not None else True,
        )

        return {
            "status": "success" if result.success else "error",
            "ats_type": result.ats_type,
            "job_url": result.job_url,
            "fields_filled": result.fields_filled,
            "duration_seconds": result.duration_seconds,
            "screenshot_path": result.screenshot_path,
            "log": result.log,
            "error": result.error,
        }
    except ImportError as ie:
        raise HTTPException(
            status_code=500,
            detail=f"Auto-apply dependency missing: {str(ie)}. Run: pip install playwright && python -m playwright install chromium",
        )
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Auto-apply failed: {str(e)}"
        )


@app.get("/api/auto-apply/screenshot/{filename}", dependencies=[Depends(require_api_auth)])
def get_screenshot(filename: str):
    """Serve a verification screenshot from the auto-apply engine."""
    screenshot_dir = os.path.join(os.path.dirname(__file__), "apply_screenshots")
    filepath = os.path.join(screenshot_dir, filename)

    # Prevent path traversal and sibling-directory prefix bypasses
    real_dir = os.path.realpath(screenshot_dir)
    real_path = os.path.realpath(filepath)
    try:
        is_within = (
            os.path.commonpath([real_dir, real_path]) == real_dir
            and real_path != real_dir
        )
    except ValueError:
        is_within = False

    if not is_within:
        raise HTTPException(status_code=403, detail="Access denied.")

    if not os.path.isfile(real_path):
        raise HTTPException(status_code=404, detail="Screenshot not found.")

    return FileResponse(real_path, media_type="image/png")


@app.get("/api/profile/status", dependencies=[Depends(require_api_auth)])
@limiter.limit("30/minute")
def profile_status(request: Request):
    """Check if the candidate profile is configured."""
    try:
        from candidate_profile import load_profile

        profile = load_profile()
        return {
            "configured": profile.is_configured,
            "name": profile.full_name,
            "email": profile.email,
            "has_resume": profile.has_resume,
            "fields_filled": sum(1 for v in profile.to_form_dict().values() if v),
            "total_fields": len(profile.to_form_dict()),
        }
    except Exception as e:
        return {
            "configured": False,
            "error": str(e),
        }


@app.get("/api/email/status", dependencies=[Depends(require_api_auth)])
@limiter.limit("30/minute")
def email_status(request: Request):
    """Check configuration and health of email job copilot."""
    try:
        from email_copilot import EmailReader, NotificationManager, EmailCopilot
    except ImportError:
        return {"configured": False, "error": "Email copilot module not installed"}
    try:
        reader = EmailReader()
        notifs = NotificationManager.load_notifications()
        jobs = EmailCopilot.load_actionable_jobs()
        return {
            "configured": reader.is_configured(),
            "host": reader.host,
            "user": reader.user,
            "unread_notifications": len([n for n in notifs if not n.get("read", False)]),
            "total_notifications": len(notifs),
            "actionable_jobs": len(jobs),
        }
    except Exception as e:
        return {"configured": False, "error": str(e)}


class EmailScanRequest(BaseModel):
    limit: Optional[int] = 15
    unread_only: Optional[bool] = True
    simulate: Optional[bool] = False
    auto_apply: Optional[bool] = False
    fit_threshold: Optional[int] = 75


@app.post("/api/email/scan", dependencies=[Depends(require_api_auth)])
@limiter.limit("10/minute")
def email_scan(request: Request, payload: EmailScanRequest):
    """Scan inbox or run simulation to process emails, notify on recruiters, and extract jobs."""
    try:
        from email_copilot import EmailCopilot, EmailReader
    except ImportError:
        raise HTTPException(status_code=503, detail="Email copilot module not configured")
    try:
        reader = EmailReader()
        copilot = EmailCopilot(reader=reader)

        if payload.simulate or not reader.is_configured():
            results = copilot.run_simulation(
                auto_apply_enabled=payload.auto_apply,
                fit_threshold=payload.fit_threshold,
            )
            mode = "simulation"
        else:
            results = copilot.scan_inbox(
                limit=payload.limit or 15,
                unread_only=payload.unread_only if payload.unread_only is not None else True,
                auto_apply_enabled=payload.auto_apply,
                fit_threshold=payload.fit_threshold,
            )
            mode = "live"

        return {"mode": mode, "results": results}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Email scan failed: {str(e)}")


@app.get("/api/email/notifications", dependencies=[Depends(require_api_auth)])
@limiter.limit("60/minute")
def email_notifications(request: Request):
    """Retrieve notifications triggered by recruiter outreach, interview invites, and high-fit jobs."""
    try:
        from email_copilot import NotificationManager
    except ImportError:
        raise HTTPException(status_code=503, detail="Email copilot module not configured")
    try:
        return {"notifications": NotificationManager.load_notifications()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/email/jobs", dependencies=[Depends(require_api_auth)])
@limiter.limit("60/minute")
def email_jobs(request: Request):
    """Retrieve actionable jobs extracted from emails."""
    try:
        from email_copilot import EmailCopilot
    except ImportError:
        raise HTTPException(status_code=503, detail="Email copilot module not configured")
    try:
        return {"jobs": EmailCopilot.load_actionable_jobs()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class EmailApplyRequest(BaseModel):
    job_url: str
    job_title: Optional[str] = ""
    job_company: Optional[str] = ""
    job_description: Optional[str] = ""


@app.post("/api/email/apply", dependencies=[Depends(require_api_auth)])
@limiter.limit("10/minute")
def email_apply(request: Request, payload: EmailApplyRequest):
    """Trigger auto-apply directly for a high-fit job extracted from email."""
    clean_url = _validate_public_url(
        payload.job_url, min_len=10, empty_detail="A valid job URL is required."
    )
    try:
        from candidate_profile import load_profile
        from auto_applier.engine import run_auto_apply
        profile = load_profile()
        result = run_auto_apply(
            job_url=clean_url,
            job_title=payload.job_title or "",
            job_company=payload.job_company or "",
            job_description=payload.job_description or "",
            profile=profile,
            headless=True,
        )
        return {"result": result.to_dict()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Auto-apply execution failed: {str(e)}")


if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("server:app", host=host, port=port, reload=True)


