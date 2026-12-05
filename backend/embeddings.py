"""
JOB SeArCh — Embedding Generator
Uses Google Gemini's gemini-embedding-2 model (configured with
output_dimensionality=768) or local FastEmbed to generate 768-dimensional
vectors for job descriptions and user resumes.

Cost: $0 — Gemini embedding API is free up to 1,500 requests/minute.
"""

import hashlib
import logging
import math
import os
import re
import time
from google import genai
from google.genai import types
from config import Config

logger = logging.getLogger(__name__)

VALID_EMBEDDING_PROVIDERS = ("gemini", "fastembed", "lightweight", "auto")
JOB_EMBEDDING_PREFIX = "Represent this job posting for matching against candidate resumes: "



# ──────────────────────────────────────────
# Embedding Model Initialization (FastEmbed Local + Gemini Fallback)
# ──────────────────────────────────────────

_fastembed_model = None
_gemini_client = None


def _is_low_ram_cloud() -> bool:
    """Detect 512MB cloud tiers (e.g., Render free plan) where ONNX FastEmbed can OOM."""
    return (
        os.getenv("RENDER", "").strip().lower() == "true"
        or os.getenv("DISABLE_LOCAL_FASTEMBED", "").strip().lower() in ("1", "true", "yes")
    )


def _compute_lightweight_vector(text: str, dims: int = 768) -> list[float]:
    """Deterministic sub-millisecond 768-dim hashed token+trigram vector (<1 MB RAM)."""
    vec = [0.0] * dims
    if not text or not text.strip():
        return vec
    tokens = re.findall(r"[a-z0-9\+\#\.]{2,}", text.lower())
    features: list[str] = list(tokens)
    for tok in tokens:
        if len(tok) >= 4:
            for i in range(len(tok) - 2):
                features.append(tok[i : i + 3])
    for feat in features:
        digest = hashlib.md5(feat.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:4], "little") % dims
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [v / norm for v in vec]
    return vec


def _get_fastembed():
    """Lazy-initialize the local FastEmbed model (768-dimensional BAAI/bge-base-en-v1.5)."""
    global _fastembed_model
    if _fastembed_model is None:
        from fastembed import TextEmbedding
        _fastembed_model = TextEmbedding(model_name="BAAI/bge-base-en-v1.5")
    return _fastembed_model


def _get_gemini_client():
    """Lazy-initialize Gemini client if configured."""
    global _gemini_client
    if _gemini_client is None and Config.GEMINI_API_KEY:
        from google import genai
        _gemini_client = genai.Client(api_key=Config.GEMINI_API_KEY)
    return _gemini_client


def get_embedding_provider() -> str:
    """Resolve and validate the active 768-dim embedding provider."""
    env_val = os.getenv("EMBEDDING_PROVIDER")
    raw = env_val if (env_val is not None and env_val.strip()) else Config.EMBEDDING_PROVIDER
    provider = (raw or "auto").strip().lower()
    if provider not in VALID_EMBEDDING_PROVIDERS:
        raise ValueError(
            f"Unsupported EMBEDDING_PROVIDER '{provider}'. "
            f"Expected one of: {', '.join(VALID_EMBEDDING_PROVIDERS)}"
        )
    return provider


if get_embedding_provider() == "auto":
    logger.warning(
        "[Embeddings] EMBEDDING_PROVIDER is set to 'auto'; vector spaces may diverge "
        "across environments if GEMINI_API_KEY or RENDER changes. Pin "
        "EMBEDDING_PROVIDER=gemini|fastembed|lightweight in production."
    )


def format_job_for_embedding(
    title: str = "",
    company: str = "",
    description: str = "",
) -> str:
    """Build a consistently prefixed job text string for embedding generation."""
    body = " ".join(
        part.strip() for part in (title, company, description) if part and part.strip()
    ).strip()
    return f"{JOB_EMBEDDING_PREFIX}{body}" if body else ""


def _embed_with_gemini(gemini, text: str) -> list[float]:
    """Generate a 768-dim embedding vector via Gemini, preserving pgvector compatibility."""
    result = gemini.models.embed_content(
        model=Config.GEMINI_EMBEDDING_MODEL,
        contents=text,
        config=types.EmbedContentConfig(
            output_dimensionality=Config.EMBEDDING_DIMENSIONS,
        ),
    )
    return list(result.embeddings[0].values)


def _embed_batch_with_gemini(gemini, texts: list[str]) -> list[list[float]]:
    """Generate 768-dim embeddings for a chunk of texts in a single Gemini API request."""
    if not texts:
        return []
    # Wrap each text as an explicit Content item so google-genai does not merge a list[str]
    # into a single multi-part Content for gemini-embedding-2.
    batch_contents = [
        types.Content(parts=[types.Part.from_text(text=t)]) for t in texts
    ]
    result = gemini.models.embed_content(
        model=Config.GEMINI_EMBEDDING_MODEL,
        contents=batch_contents,
        config=types.EmbedContentConfig(
            output_dimensionality=Config.EMBEDDING_DIMENSIONS,
        ),
    )
    embeddings = [list(emb.values) for emb in result.embeddings]
    if len(embeddings) != len(texts):
        raise RuntimeError(
            f"Gemini batch embedding count mismatch: expected {len(texts)}, got {len(embeddings)}"
        )
    return embeddings


def _embed_single_local(text: str, force_lightweight: bool = False) -> list[float]:
    """Generate a single 768-dim local vector via lightweight hashing or FastEmbed."""
    if force_lightweight or _is_low_ram_cloud():
        return _compute_lightweight_vector(text, Config.EMBEDDING_DIMENSIONS)
    model = _get_fastembed()
    embeddings = list(model.embed([text[:4000]]))
    return [float(x) for x in embeddings[0]]


def _embed_batch_local(
    texts: list[str],
    batch_size: int = 20,
    force_lightweight: bool = False,
) -> list[list[float]]:
    """Generate 768-dim local vectors in batch via lightweight hashing or FastEmbed."""
    if force_lightweight or _is_low_ram_cloud():
        all_embeddings = [
            _compute_lightweight_vector(t or "", Config.EMBEDDING_DIMENSIONS)
            for t in texts
        ]
        print(f"  [Embeddings] ✓ Generated {len(all_embeddings)} lightweight vectors (Low-RAM Cloud)")
        return all_embeddings
    model = _get_fastembed()
    cleaned_texts = [(t[:4000] if t else " ") for t in texts]
    embeddings = list(model.embed(cleaned_texts, batch_size=batch_size))
    all_embeddings = [[float(x) for x in emb] for emb in embeddings]
    print(f"  [Embeddings] ✓ Generated {len(all_embeddings)} vectors via FastEmbed (Local)")
    return all_embeddings


# ──────────────────────────────────────────
# Single Text → Vector
# ──────────────────────────────────────────

def generate_embedding(text: str) -> list[float]:
    """
    Generate a 768-dimensional embedding vector for a single text.
    Respects EMBEDDING_PROVIDER (gemini | fastembed | lightweight | auto).
    """
    if not text or not text.strip():
        return [0.0] * Config.EMBEDDING_DIMENSIONS

    provider = get_embedding_provider()

    if provider == "lightweight":
        return _embed_single_local(text, force_lightweight=True)
    if provider == "fastembed":
        model = _get_fastembed()
        embeddings = list(model.embed([text[:4000]]))
        return [float(x) for x in embeddings[0]]

    gemini = _get_gemini_client()
    if provider == "gemini":
        if gemini is None:
            raise RuntimeError("EMBEDDING_PROVIDER='gemini' requires GEMINI_API_KEY.")
        return _embed_with_gemini(gemini, text[:8000])

    # Auto mode: try Gemini if API key is present, otherwise local fallback
    if gemini is not None:
        try:
            return _embed_with_gemini(gemini, text[:8000])
        except Exception as e:
            print(f"[Embeddings] Gemini embedding failed, falling back to local FastEmbed: {e}")

    return _embed_single_local(text)


# ──────────────────────────────────────────
# Batch Text → Vectors (with rate limiting)
# ──────────────────────────────────────────

def generate_embeddings_batch(
    texts: list[str],
    batch_size: int = 20,
    delay_between_batches: float = 1.0,
) -> list[list[float]]:
    """
    Generate 768-dimensional embeddings for multiple texts.

    Uses chunked Gemini batch API requests (`contents=[Content, ...]`) when Gemini
    is active, preserving exact ordering and falling back only in `auto` mode.
    """
    if not texts:
        return []

    provider = get_embedding_provider()

    if provider == "lightweight":
        return _embed_batch_local(texts, batch_size=batch_size, force_lightweight=True)
    if provider == "fastembed":
        model = _get_fastembed()
        cleaned_texts = [(t[:4000] if t else " ") for t in texts]
        embeddings = list(model.embed(cleaned_texts, batch_size=batch_size))
        return [[float(x) for x in emb] for emb in embeddings]

    gemini = _get_gemini_client()
    if provider == "gemini" and gemini is None:
        raise RuntimeError("EMBEDDING_PROVIDER='gemini' requires GEMINI_API_KEY.")
    if gemini is None:
        return _embed_batch_local(texts, batch_size=batch_size)

    chunk_size = max(1, min(batch_size, 100))
    all_embeddings: list[list[float]] = []
    total = len(texts)

    for i in range(0, total, chunk_size):
        batch = texts[i : i + chunk_size]
        batch_num = (i // chunk_size) + 1
        total_batches = (total + chunk_size - 1) // chunk_size

        print(
            f"  [Embeddings] Batch {batch_num}/{total_batches} "
            f"({len(batch)} texts)..."
        )

        chunk_vectors: list[list[float] | None] = [None] * len(batch)
        non_empty_indices: list[int] = []
        non_empty_texts: list[str] = []

        for idx, text in enumerate(batch):
            truncated = text[:8000] if text else ""
            if not truncated.strip():
                chunk_vectors[idx] = [0.0] * Config.EMBEDDING_DIMENSIONS
            else:
                non_empty_indices.append(idx)
                non_empty_texts.append(truncated)

        if non_empty_texts:
            try:
                batch_vecs = _embed_batch_with_gemini(gemini, non_empty_texts)
                for idx, vec in zip(non_empty_indices, batch_vecs):
                    chunk_vectors[idx] = vec
            except Exception as e:
                if provider == "gemini":
                    raise
                print(
                    f"    [Embeddings] Gemini batch embedding failed ({e}), "
                    "falling back to local embeddings..."
                )
                return _embed_batch_local(texts, batch_size=batch_size)

        all_embeddings.extend(vec for vec in chunk_vectors if vec is not None)

        if i + chunk_size < total and delay_between_batches > 0:
            time.sleep(delay_between_batches)

    print(f"  [Embeddings] ✓ Generated {len(all_embeddings)} vectors")
    return all_embeddings


# ──────────────────────────────────────────
# Resume-Specific Embedding
# ──────────────────────────────────────────

def embed_resume(resume_text: str) -> list[float]:
    """
    Generate an optimized embedding for a user's resume.
    Prepends a task instruction to improve retrieval quality.
    """
    # Adding a retrieval prefix helps the embedding model understand
    # the intent and improves cosine similarity matching accuracy
    prefixed = (
        "Represent this job candidate's resume for matching against job descriptions: "
        + resume_text
    )
    return generate_embedding(prefixed)


def embed_job_description(description: str) -> list[float]:
    """
    Generate an optimized embedding for a job description.
    """
    prefixed = format_job_for_embedding(description=description)
    return generate_embedding(prefixed)


# ──────────────────────────────────────────
# Standalone test
# ──────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 60)
    print("JOB SeArCh — Embedding Generator Test")
    print("=" * 60)

    test_resume = (
        "Full-stack software engineer with 4 years of experience in Flutter, "
        "TypeScript, React, Python, PostgreSQL, and Supabase. Built real-time "
        "collaborative apps and RAG-based search engines."
    )

    test_job = (
        "Senior Flutter Engineer wanted to build cross-platform mobile and web "
        "apps. Must have experience with Dart, state management (Bloc/Riverpod), "
        "REST APIs, and PostgreSQL."
    )

    print("\nGenerating resume embedding...")
    resume_vec = embed_resume(test_resume)
    print(f"  Vector dimensions: {len(resume_vec)}")
    print(f"  First 5 values: {resume_vec[:5]}")

    print("\nGenerating job embedding...")
    job_vec = embed_job_description(test_job)
    print(f"  Vector dimensions: {len(job_vec)}")
    print(f"  First 5 values: {job_vec[:5]}")

    # Calculate cosine similarity manually
    import math

    dot = sum(a * b for a, b in zip(resume_vec, job_vec))
    mag_a = math.sqrt(sum(a * a for a in resume_vec))
    mag_b = math.sqrt(sum(b * b for b in job_vec))
    similarity = dot / (mag_a * mag_b) if mag_a and mag_b else 0

    print(f"\n✓ Cosine similarity between resume & job: {similarity:.4f}")
    print(f"  (1.0 = perfect match, 0.0 = no relation)")
