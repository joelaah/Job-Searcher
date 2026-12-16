# 🚀 JOB SeArCh — Autonomous AI Job Hunting & Semantic Matching Engine

<p align="center">
  <img src="https://img.shields.io/badge/Flutter-3.x%20Web-02569B?logo=flutter&logoColor=white" alt="Flutter Web" />
  <img src="https://img.shields.io/badge/Python-3.12%20FastAPI-009688?logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Supabase-pgvector%20HNSW-3ECF8E?logo=supabase&logoColor=white" alt="Supabase" />
  <img src="https://img.shields.io/badge/AI-Google%20Gemini%20%26%20Groq-4285F4?logo=google&logoColor=white" alt="Gemini & Groq" />
  <img src="https://img.shields.io/badge/Embeddings-768--dim%20FastEmbed-FF6F00?logo=huggingface&logoColor=white" alt="FastEmbed" />
  <img src="https://img.shields.io/badge/Security-Zero--Knowledge%20RAM%20Vault-E0234E?logo=shield&logoColor=white" alt="Zero-Knowledge" />
  <img src="https://img.shields.io/badge/Tests-28%2F28%20Backend%20%7C%2036%2F36%20Flutter-brightgreen?logo=checkmarx&logoColor=white" alt="Tests Passing" />
  <img src="https://img.shields.io/badge/License-MIT-green" alt="MIT License" />
</p>

<p align="center">
  <a href="https://joelaah.github.io/Job-Searcher/"><strong>🌐 Launch Live Web Application</strong></a> •
  <a href="docs/DEMO_WALKTHROUGH.md"><strong>🎬 Demo Reel & Walkthrough</strong></a> •
  <a href="docs/ARCHITECTURE.md"><strong>🏛️ Architecture Spec</strong></a> •
  <a href="docs/API_REFERENCE.md"><strong>🔌 API Reference</strong></a> •
  <a href="docs/SECURITY.md"><strong>🛡️ Security Model</strong></a>
</p>

---

## 🧭 Executive Overview
**JOB SeArCh** is an intelligent, privacy-first career discovery and automated application system. Built for modern engineers, it eliminates generic job board spam by combining **deep semantic vector search**, an **adaptive reinforcement learning loop**, and a **Zero-Knowledge local credential vault** for rapid, private job applications.

Rather than relying on basic keyword matching, the engine projects candidate resumes and real-time scraped job postings into a shared **768-dimensional latent space**, calculating genuine contextual fit, identifying skill gaps, and generating personalized recruiter pitches.

---

## 🏛️ System Architecture

```mermaid
flowchart TB
    subgraph Client["Flutter Web Frontend (Client-Side)"]
        UI["Marine Glassmorphism Bento Grid\n(Dashboard, Telemetry, Radar)"]
        BLOC["JobBloc State Machine\n(Stream-based Reactive Engine)"]
        VAULT["Zero-Knowledge Credential Vault\n(RAM-Isolated Password Manager)"]
        CANVAS["Latent Space Constellation\n(Interactive 2D Cosine Projection)"]
        
        UI <--> BLOC
        BLOC <--> CANVAS
        UI -.-> VAULT
    end

    subgraph Backend["FastAPI Microservice (Python 3.12)"]
        GATEWAY["API Gateway + SlowAPI Rate Limiter\n(CORS, Throttling, Request Guard)"]
        SCRAPERS["Multi-Source ATS Scraper Fleet\n(Ashby, Greenhouse, Lever, Custom URL)"]
        EMBED["Embedding Pipeline\n(768-dim FastEmbed / Gemini Embedding 2)"]
        REASONER["LLM Reranker & Pitch Synthesizer\n(Gemini 3.5 Flash-Lite / Groq Qwen)"]
        
        GATEWAY --> SCRAPERS
        SCRAPERS --> EMBED
        EMBED --> REASONER
    end

    subgraph Database["Supabase Cloud Infrastructure"]
        PG["PostgreSQL 15 Database"]
        PGVEC["pgvector Extension\n(HNSW Cosine Similarity Index)"]
        RPC["match_jobs_for_user() Vector RPC Function"]
        TELEMETRY["user_profiles & user_job_interactions"]
        
        PG --- PGVEC
        PGVEC --- RPC
        PG --- TELEMETRY
    end

    BLOC <-->|REST API / Scrape Requests| GATEWAY
    BLOC <-->|Vector RPC / Real-time Queries| RPC
    EMBED -->|Upsert Dense Vectors| PGVEC
    REASONER -->|Persist Rationale & Fit Analysis| PG
```

### Core Innovations
1. **Marine Glassmorphism Bento Grid**: Bespoke dark-mode UI (`#0A192F` navy with `#00E5FF` electric cyan and `#26A69A` seafoam accents) featuring real-time market salary telemetry, candidate percentile radar, and interactive filter strips.
2. **2D Latent Space Constellation Visualizer**: Canvas rendering real-time semantic affinity and cosine proximity between candidate preferences and live job clusters in dynamic orbit.
3. **Zero-Knowledge Local Credential Vault**: Candidate application logins exist solely within local RAM/client state. Passwords are never sent to remote backends or databases, protecting applicant credentials.
4. **Autonomous ATS Auto-Applier (Playwright Engine)**: Headless browser automation driver with stealth anti-detection (Cloudflare Turnstile mitigation) and human-in-the-loop review for **Ashby**, **Greenhouse**, and **Lever** forms. Never auto-submits without explicit applicant verification.
5. **Dynamic Heuristic Re-ranking & Semantic Affinity Loop**: Client-side reactive BLoC state recalculates domain biases, tech-stack affinities, and role steering vectors in real time, paired with an offline/backend 768-dim dense embedding pipeline (FastEmbed `bge-base-en-v1.5` + Supabase `pgvector` HNSW index).
6. **Web Demo Mixed Content Resilience**: On hosted HTTPS web environments (e.g., GitHub Pages), the client employs direct public ATS endpoints and an interactive simulation mode, avoiding browser Strict Mixed Content blocks while allowing full live Playwright automation in local desktop environments.

---

## 🌟 Visual Showcase & Product Walkthrough

<p align="center">
  <a href="docs/assets/demo_reel.mp4"><strong>🎬 Watch Full Demo Reel Video (MP4)</strong></a> •
  <a href="docs/assets/voiceover_demo.mp3"><strong>🎙️ Listen to Walkthrough Audio (MP3)</strong></a> •
  <a href="docs/DEMO_WALKTHROUGH.md"><strong>📜 Read Walkthrough Guide</strong></a>
</p>

<p align="center">
  <a href="docs/assets/demo_reel.mp4">
    <img src="docs/assets/hero_dashboard.jpg" alt="JOB SeArCh Desktop Dashboard - Click to Watch Reel" width="100%" />
  </a>
</p>
<p align="center"><em>Real-time desktop dashboard featuring the Marine Glassmorphism Bento Grid, 98% AI Match indicators, 2D Latent Space Constellation, and Market Salary Telemetry. (Click preview above or <a href="docs/assets/demo_reel.mp4">click here to watch the full 90-second Demo Reel</a>).</em></p>

<p align="center">
  <img src="docs/assets/vault_scraper.jpg" alt="Zero-Knowledge Vault & Live ATS Scraper" width="100%" />
</p>
<p align="center"><em>RAM-only isolated credential assistant modal with 1-click auto-fill alongside real-time live ATS crawling streams.</em></p>

---

## ⚡ API & Backend Reference

The Python FastAPI backend exposes high-performance REST endpoints protected by IP rate limiting:

| Method | Endpoint | Rate Limit | Purpose |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | 60/min | System and scraper health telemetry |
| `POST` | `/api/score-jobs` | 20/min | Semantic similarity + LLM fit scoring (Gemini/Groq) |
| `POST` | `/api/scrape-url` | 10/min | Live headless extraction from an arbitrary careers URL |
| `POST` | `/api/scrape-all` | 2/hour | Batch synchronization across Greenhouse, Lever, and Ashby boards |
| `POST` | `/api/auto-apply` | 5/min | Playwright stealth form pre-filler with human-in-the-loop controls (local desktop/Docker) |
| `GET` | `/api/profile/status` | 30/min | Local candidate profile verification status |

### Live URL Scraper Payload (`POST /api/scrape-url`)
```bash
curl -X POST "http://localhost:8000/api/scrape-url" \
  -H "Content-Type: application/json" \
  -d '{"url": "https://boards.greenhouse.io/figma", "max_jobs": 15}'
```
**Response (`200 OK`)**:
```json
{
  "status": "success",
  "url": "https://boards.greenhouse.io/figma",
  "count": 1,
  "jobs": [
    {
      "title": "Senior Systems Engineer",
      "company": "Figma",
      "location": "San Francisco, CA / Remote",
      "is_remote": true,
      "salary_min": 180000,
      "salary_max": 220000,
      "job_url": "https://boards.greenhouse.io/figma/jobs/...",
      "description": "Building high-performance collaborative graphics engines...",
      "tags": ["C++", "Rust", "WebAssembly", "Live Scraped"],
      "source": "greenhouse",
      "posted_at": "2026-03-30"
    }
  ]
}
```
*For complete endpoint schemas and cURL examples, see [`docs/API_REFERENCE.md`](docs/API_REFERENCE.md).*

---

## 🛡️ Security & Privacy Considerations

- **Zero-Knowledge RAM-Only Isolation**: Passwords and application credentials loaded via CSV exist **only within Dart runtime heap memory**. No cookies, `localStorage`, `sessionStorage`, or backend databases store sensitive credentials. Refreshing the browser tab purges the heap immediately.
- **Anti-SSRF Protections**: Scraper endpoints reject loopback and private IP blocks (`127.0.0.1`, `10.0.0.0/8`, `192.168.0.0/16`, `169.254.169.254`), permitting only valid public `http://` and `https://` schemas.
- **Rate-Limiting Defense**: Outbound scraping and inbound queries are guarded by `slowapi` to prevent abuse.
- **Unauthenticated Endpoints (Documented Limitation)**: `/api/profile/status`, `/api/email/*`, `/api/scrape-url`, and `/api/auto-apply` currently have no authentication layer, as the FastAPI backend is designed for local desktop/single-user execution.
- **Supabase RLS & Key Separation**: Anonymous client tokens are restricted by Row Level Security; service-role privileges reside strictly on the private server.
- *Detailed security disclosures available in [`docs/SECURITY.md`](docs/SECURITY.md).*

---

## 🧪 Automated Testing & Verification

Both the frontend client and the Python backend feature automated test suites verifying data models, state transitions, parsing logic, and API endpoints.

### Run Flutter Test Suite (36/36 Passing)
```bash
# Runs JobModel, LocalCredential, BLoC, and widget tests
flutter test
```
```
00:00 +0: loading test/job_bloc_scoring_test.dart
...
36 tests passed across 7 test files!
```

### Run Python Backend Test Suite (28/28 Passing)
```bash
cd backend
python -m unittest test_server.py -v
```
```
Ran 28 tests in 6.162s (mocked scrapers/LLM/embeddings/profile)

OK
```

---

## 🚀 Getting Started Locally

### Prerequisites
- [Flutter SDK](https://docs.flutter.dev/get-started/install) (v3.22+ recommended)
- [Python](https://www.python.org/) 3.10+
- Free [Supabase Account](https://supabase.com/) & [Google AI Studio Key](https://aistudio.google.com/apikey)

### 1. Clone the Repository
```bash
git clone https://github.com/joelaah/job-searcher.git
cd job-searcher
```

### 2. Configure Environment Variables
Copy `.env.example` in the `backend/` directory:
```bash
cp backend/.env.example backend/.env
```
Fill in your credentials:
```env
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=your-supabase-anon-or-secret-key
GEMINI_API_KEY=your-gemini-api-key
GROQ_API_KEY=your-groq-api-key
```

### 3. Initialize the Database
Open your Supabase **SQL Editor**, paste the contents of [`backend/db_schema.sql`](backend/db_schema.sql), and click **Run**.

### 4. Start the Python Backend Service
```bash
cd backend
pip install -r requirements.txt
uvicorn server:app --reload --port 8000
```

### 5. Launch the Flutter Web Frontend
```bash
# In the project root directory
flutter pub get
flutter run -d chrome --web-port=5000
```
Open **`http://localhost:5000/`** in your browser.

---

## 🌐 Deployment to GitHub Pages

The repository includes a GitHub Actions workflow (`.github/workflows/deploy.yml`):
- Pushing to `main` builds the Flutter Web application in release mode.
- Deployed live at: **[`https://joelaah.github.io/Job-Searcher/`](https://joelaah.github.io/Job-Searcher/)**

---

## 🔐 Data Storage, Session Persistence & PWA Architecture

JOB SeArCh is architected with a privacy-first, frictionless access model engineered for recruiters and candidates alike:

| Layer | Technology | Storage Scope & Security Guarantee |
|:--|:--|:--|
| **Client Session Persistence** | `shared_preferences` / Browser `localStorage` | **Instant Resume & Persistence**: Saved roles, application status (`applied`, `dismissed`), and scraped job caches persist across page reloads without forcing mandatory account sign-up. |
| **Credential Assistant** | Volatile RAM Isolated Vault | **Zero-Knowledge**: Candidate application portal logins remain strictly in browser memory. Passwords and credentials never touch network requests, FastAPI logs, or Supabase tables. |
| **Vector Engine** | Supabase `pgvector` (PostgreSQL 15) | **HNSW Cosine Similarity**: 768-dimensional job embeddings queryable via database RPC functions (`match_jobs_for_user`) for cosine similarity retrieval (with deterministic MD5-trigram fallback in `embeddings.py` when running on Render without `GEMINI_API_KEY`). |
| **Web App Shell** | Web Manifest + `flutter_bootstrap.js` | **Installable Web App**: Installable from Chrome/Edge/Safari with branded Marine Glassmorphism theme shell (`#040C12` background, `#0EA5E9` cyan theme), using standard Flutter bootstrap (`web/index.html`) without a custom Service Worker. |

### 📲 Progressive Web App (PWA) Installation
Recruiters and candidates can install JOB SeArCh directly without app store friction:
- **Desktop (Chrome / Edge / Brave)**: Click the **Install JOB SeArCh** icon in the URL omnibox or menu -> **Install**.
- **Mobile (iOS Safari)**: Tap **Share** -> **Add to Home Screen**.
- **Mobile (Android Chrome)**: Tap **Install App** on the install banner.
Once installed, it runs in a dedicated standalone window with zero browser chrome, full desktop multitasking, and instant launch capability.

---

## 🛠️ Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend Web** | Flutter Web 3.x, Dart 3, `flutter_bloc`, `google_fonts`, Glassmorphism CSS |
| **Backend API** | Python 3.12, FastAPI, Uvicorn, SlowAPI, Pydantic |
| **Database & Vector Tier** | Supabase, PostgreSQL 15, `pgvector`, HNSW Cosine Index |
| **AI & Embeddings** | FastEmbed (`BAAI/bge-base-en-v1.5`), Google `gemini-embedding-2` (768d), Google `gemini-3.5-flash-lite`, Groq (`qwen/qwen3.8-27b`) |
| **Scraping Engine** | BeautifulSoup4, lxml, Requests, Scrapling stealth fetchers |
| **Testing** | Flutter Test framework, Python `unittest`, FastAPI `TestClient` |
| **CI/CD** | GitHub Actions, GitHub Pages |

---

## 📄 License
This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.
