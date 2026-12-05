"""
Unit & Integration Tests for JOB SeArCh FastAPI Backend
Run with: python -m unittest test_server.py
"""

import os
import sys
import unittest
from unittest.mock import patch, MagicMock

# Ensure backend root is on sys.path for direct or parent-directory test execution
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi.testclient import TestClient
from server import app
from scraper import ScrapedJob


class TestJobSearchAPI(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_health_check(self):
        """Verify the health check endpoint returns 200 and online services."""
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "healthy")
        self.assertEqual(data["version"], "2.0.0")
        self.assertIn("services", data)
        self.assertEqual(data["services"]["scraper"], "online")
        self.assertEqual(data["services"]["greenhouse"], "ready")
        self.assertEqual(data["services"]["lever"], "ready")
        self.assertEqual(data["services"]["ashby"], "ready")
        self.assertEqual(data["services"]["auto_apply"], "ready")

    def test_scrape_url_empty_validation(self):
        """Verify endpoint rejects empty or whitespace-only URLs with 400."""
        response = self.client.post("/api/scrape-url", json={"url": "   ", "max_jobs": 10})
        self.assertEqual(response.status_code, 400)
        self.assertIn("A valid URL is required", response.json()["detail"])

    def test_scrape_url_short_validation(self):
        """Verify endpoint rejects too-short URLs (< 4 chars) with 400."""
        response = self.client.post("/api/scrape-url", json={"url": "ab", "max_jobs": 10})
        self.assertEqual(response.status_code, 400)

    @patch("server.scrape_custom_url")
    def test_scrape_url_success(self, mock_scrape):
        """Verify successful scraping returns structured jobs matching ScrapedJob schema."""
        mock_job = ScrapedJob(
            title="Senior Systems Engineer",
            company="Acme Corp",
            location="Remote",
            is_remote=True,
            salary_min=160000,
            salary_max=200000,
            job_url="https://acme.com/jobs/1",
            description="High-throughput distributed systems development.",
            tags=["Go", "Distributed Systems", "Cloud"],
            source="custom_url",
            posted_at="2026-03-30",
        )
        mock_scrape.return_value = [mock_job]

        response = self.client.post(
            "/api/scrape-url",
            json={"url": "https://acme.com/careers", "max_jobs": 25}
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "success")
        self.assertEqual(data["count"], 1)
        job = data["jobs"][0]
        self.assertEqual(job["title"], "Senior Systems Engineer")
        self.assertEqual(job["company"], "Acme Corp")
        self.assertEqual(job["salary_min"], 160000)
        self.assertEqual(job["job_url"], "https://acme.com/jobs/1")
        self.assertTrue(job["is_remote"])

    def test_scraped_job_model_to_dict(self):
        """Verify ScrapedJob dataclass serialization and formatting."""
        job = ScrapedJob(
            title="AI Researcher",
            company="DeepMind Partner",
            location="San Francisco, CA",
            is_remote=False,
            salary_min=180000,
            salary_max=240000,
            job_url="https://example.com/apply/42",
            description="Developing next-generation reasoning agents.",
            tags=["AI", "PyTorch", "Transformers"],
            source="greenhouse",
        )
        d = job.to_dict()
        self.assertEqual(d["title"], "AI Researcher")
        self.assertEqual(d["company"], "DeepMind Partner")
        self.assertEqual(d["tags"], ["AI", "PyTorch", "Transformers"])
        self.assertEqual(d["source"], "greenhouse")
        self.assertEqual(d["job_url"], "https://example.com/apply/42")
        self.assertFalse(d["is_remote"])

    def test_ssrf_blocking_loopback(self):
        """Verify endpoint rejects loopback IP addresses (SSRF prevention)."""
        response = self.client.post(
            "/api/scrape-url",
            json={"url": "http://127.0.0.1:8000/internal", "max_jobs": 10},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Restricted or invalid target URL", response.json()["detail"])

    def test_ssrf_blocking_metadata(self):
        """Verify endpoint rejects cloud metadata IP addresses."""
        response = self.client.post(
            "/api/scrape-url",
            json={"url": "http://169.254.169.254/latest/meta-data/", "max_jobs": 10},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Restricted or invalid target URL", response.json()["detail"])

    def test_ssrf_blocking_private_subnet(self):
        """Verify endpoint rejects private RFC 1918 subnets."""
        response = self.client.post(
            "/api/scrape-url",
            json={"url": "http://192.168.1.1/admin", "max_jobs": 10},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Restricted or invalid target URL", response.json()["detail"])

    def test_cors_trusted_origin(self):
        """Verify CORS allows trusted GitHub Pages origin."""
        response = self.client.options(
            "/api/scrape-url",
            headers={
                "Origin": "https://joelaah.github.io",
                "Access-Control-Request-Method": "POST",
            },
        )
        self.assertEqual(
            response.headers.get("access-control-allow-origin"),
            "https://joelaah.github.io",
        )

    def test_work_authorization_international_applicant(self):
        """Verify international candidate in India is not misrepresented for US roles."""
        from auto_applier.question_answerer import determine_work_auth_answer, answer_screening_question

        india_candidate = {
            "country": "India",
            "work_auth_country": "India",
            "authorized_to_work": True,
            "requires_sponsorship": False,
            "authorized_in_us": False,
            "requires_us_sponsorship": True,
            "authorized_countries": ["India"],
        }

        # US work authorization question -> Must answer No
        ans_us_auth = determine_work_auth_answer(
            "Are you legally authorized to work in the United States?",
            india_candidate,
        )
        self.assertEqual(ans_us_auth, "No")

        # US work auth with regex \bus\b phrasing -> Must answer No
        ans_us_word_boundary = determine_work_auth_answer(
            "Do you have US work authorization?",
            india_candidate,
        )
        self.assertEqual(ans_us_word_boundary, "No")

        # Compound sponsorship question mentioning work authorization -> Must answer Yes
        ans_compound_sponsor = determine_work_auth_answer(
            "Do you now or in the future require sponsorship for work authorization in the US?",
            india_candidate,
        )
        self.assertEqual(ans_compound_sponsor, "Yes")

        # Inverted negative sponsorship question -> Must answer No (they DO require sponsorship)
        ans_negative_sponsor = determine_work_auth_answer(
            "Will you NOT require visa sponsorship to work in the United States?",
            india_candidate,
        )
        self.assertEqual(ans_negative_sponsor, "No")

        # "Authorized without sponsorship" question -> Must answer No
        ans_auth_without_sponsor = determine_work_auth_answer(
            "Are you legally authorized to work in the United States without sponsorship?",
            india_candidate,
        )
        self.assertEqual(ans_auth_without_sponsor, "No")

        # US visa sponsorship question -> Must answer Yes
        ans_us_sponsor = determine_work_auth_answer(
            "Will you now or in the future require visa sponsorship to work in the United States?",
            india_candidate,
        )
        self.assertEqual(ans_us_sponsor, "Yes")

        # India work authorization -> Must answer Yes
        ans_india_auth = determine_work_auth_answer(
            "Are you legally authorized to work in India?",
            india_candidate,
        )
        self.assertEqual(ans_india_auth, "Yes")

        # India sponsorship -> Must answer No
        ans_india_sponsor = determine_work_auth_answer(
            "Will you require visa sponsorship to work in India?",
            india_candidate,
        )
        self.assertEqual(ans_india_sponsor, "No")

        # Third-party unauthorized country (UK) -> Must answer Yes to sponsorship
        ans_uk_sponsor = determine_work_auth_answer(
            "Will you require visa sponsorship to work in the United Kingdom?",
            india_candidate,
        )
        self.assertEqual(ans_uk_sponsor, "Yes")

        # General screening question wrapper
        ans_screening = answer_screening_question(
            question="Are you authorized to work in the United States?",
            job_title="Software Engineer",
            job_company="Stripe",
            job_description="Remote US role",
            resume_text="Backend engineer in India",
            candidate_info=india_candidate,
        )
        self.assertEqual(ans_screening, "No")

    def test_candidate_profile_work_auth_loading(self):
        """Verify CandidateProfile loads jurisdiction-aware work authorization hermetically without local dependency."""
        import tempfile
        from candidate_profile import load_profile

        # 1. Non-existent file gracefully returns empty unconfigured profile
        empty_profile = load_profile("non_existent_fixture.yaml")
        self.assertFalse(empty_profile.is_configured)
        self.assertEqual(empty_profile.work_auth.country, "United States")

        # 2. Template candidate_profile.example.yaml must exist and parse as valid
        example_path = os.path.join(os.path.dirname(__file__), "candidate_profile.example.yaml")
        self.assertTrue(os.path.exists(example_path), "candidate_profile.example.yaml template must exist")
        template_profile = load_profile(example_path)
        self.assertTrue(template_profile.is_configured)
        self.assertEqual(template_profile.email, "jane.doe@example.com")
        self.assertEqual(template_profile.work_auth.country, "United States")

        # 3. Custom international work auth loading via isolated temporary file
        custom_yaml = """
user:
  first_name: "Test"
  email: "test@example.com"
work_authorization:
  country: "India"
  authorized_to_work: true
  requires_sponsorship: false
  authorized_in_us: false
  requires_us_sponsorship: true
  authorized_countries:
    - "India"
"""
        with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False, encoding="utf-8") as f:
            f.write(custom_yaml)
            tmp_name = f.name

        try:
            profile = load_profile(tmp_name)
            self.assertEqual(profile.work_auth.country, "India")
            self.assertFalse(profile.work_auth.authorized_in_us)
            self.assertTrue(profile.work_auth.requires_us_sponsorship)
            self.assertIn("India", profile.work_auth.authorized_countries)

            form_dict = profile.to_form_dict()
            self.assertEqual(form_dict["work_auth_country"], "India")
            self.assertFalse(form_dict["authorized_in_us"])
            self.assertTrue(form_dict["requires_us_sponsorship"])
        finally:
            if os.path.exists(tmp_name):
                os.remove(tmp_name)

    def test_detect_ats_type(self):
        """Verify ATS type detection across Ashby, Greenhouse, Lever, and Generic URLs."""
        from auto_applier.engine import detect_ats_type, ATSType

        self.assertEqual(
            detect_ats_type("https://jobs.ashbyhq.com/linear/123"),
            ATSType.ASHBY,
        )
        self.assertEqual(
            detect_ats_type("https://boards.greenhouse.io/figma/jobs/456"),
            ATSType.GREENHOUSE,
        )
        self.assertEqual(
            detect_ats_type("https://jobs.lever.co/netflix/789"),
            ATSType.LEVER,
        )
        self.assertEqual(
            detect_ats_type("https://careers.google.com/jobs/results/"),
            ATSType.GENERIC,
        )

    def test_stealth_evasion_script_content(self):
        """Verify stealth script overrides webdriver to false, plugins, and WebGL."""
        from auto_applier.engine import STEALTH_EVASION_SCRIPT

        self.assertIn("webdriver", STEALTH_EVASION_SCRIPT)
        self.assertIn("get: () => false", STEALTH_EVASION_SCRIPT)
        self.assertIn("navigator", STEALTH_EVASION_SCRIPT)
        self.assertIn("window.chrome", STEALTH_EVASION_SCRIPT)
        self.assertIn("PDF Viewer", STEALTH_EVASION_SCRIPT)
        self.assertIn("WebGLRenderingContext", STEALTH_EVASION_SCRIPT)
        self.assertIn("hardwareConcurrency", STEALTH_EVASION_SCRIPT)
        self.assertIn("deviceMemory", STEALTH_EVASION_SCRIPT)

    def test_config_summary_formatting(self):
        """Verify Config.summary displays AI providers, boards, and safe status."""
        from config import Config

        summary = Config.summary()
        self.assertIn("Groq API Key", summary)
        self.assertIn("Gemini API Key", summary)
        self.assertIn("Greenhouse Boards", summary)
        self.assertIn("Lever Companies", summary)
        self.assertIn("Ashby Companies", summary)

    @patch("database.get_client")
    def test_database_upsert_jobs_batching(self, mock_get_client):
        """Verify upsert_jobs batches rows rather than sending individual N+1 calls."""
        from database import upsert_jobs
        from scraper import ScrapedJob

        mock_client = MagicMock()
        mock_table = MagicMock()
        mock_upsert = MagicMock()
        mock_execute = MagicMock()

        mock_get_client.return_value = mock_client
        mock_client.table.return_value = mock_table
        mock_table.upsert.return_value = mock_upsert
        mock_upsert.execute.return_value = MagicMock(data=[{}])

        jobs = [
            ScrapedJob(
                title=f"Engineer {i}",
                company="Test Co",
                location="Remote",
                is_remote=True,
                salary_min=100000,
                salary_max=120000,
                job_url=f"https://test.co/jobs/{i}",
                description="Test description",
                tags=["Python"],
                source="test",
            )
            for i in range(5)
        ]
        embeddings = [[0.1] * 768 for _ in range(5)]

        # Call with batch_size=2 -> should result in 3 batch calls (2 + 2 + 1)
        count = upsert_jobs(jobs, embeddings, batch_size=2)
        self.assertEqual(count, 5)
        self.assertEqual(mock_table.upsert.call_count, 3)

    def test_score_jobs_empty_resume_and_empty_profile_returns_400(self):
        """Verify /api/score-jobs returns 400 when both resume_text and local profile are empty."""
        from candidate_profile import CandidateProfile

        with patch("candidate_profile.load_profile", return_value=CandidateProfile()):
            response = self.client.post(
                "/api/score-jobs",
                json={
                    "resume_text": "   ",
                    "jobs": [
                        {
                            "id": "job-1",
                            "title": "Python Engineer",
                            "company": "Acme",
                            "description": "FastAPI backend role",
                        }
                    ],
                },
            )

        self.assertEqual(response.status_code, 400)
        self.assertIn("resume_text is required", response.json()["detail"])

    @patch("server.scorer.batch_score_jobs")
    @patch("server.embeddings.generate_embeddings_batch")
    @patch("server.embeddings.embed_resume")
    def test_score_jobs_success_and_max_cap(
        self, mock_embed_resume, mock_embed_batch, mock_batch_score
    ):
        """Verify /api/score-jobs computes cosine similarity, caps max_to_score at 15, and formats output."""
        mock_embed_resume.return_value = [1.0, 0.0, 0.0]
        # 20 jobs: job-19 has perfect alignment [1,0,0], others orthogonal [0,1,0]
        mock_embed_batch.return_value = [
            [1.0, 0.0, 0.0] if i == 19 else [0.0, 1.0, 0.0] for i in range(20)
        ]

        def fake_batch_score(resume_text, jobs, max_to_score=10):
            self.assertEqual(max_to_score, 15)  # capped at 15 even when 99 requested
            self.assertEqual(jobs[0]["id"], "job-19")  # sorted highest similarity first
            self.assertAlmostEqual(jobs[0]["similarity"], 1.0, places=4)
            self.assertAlmostEqual(jobs[1]["similarity"], 0.0, places=4)
            enriched = []
            for idx, j in enumerate(jobs):
                item = dict(j)
                item.update(
                    {
                        "match_score": 92 if idx == 0 else 45,
                        "why_it_fits": ["Strong Python/FastAPI match"],
                        "skill_gaps": ["Kubernetes"],
                        "tailored_pitch": "Built production FastAPI + RAG services.",
                        "recruiter_message": "Subject: Application\n\nHello!",
                    }
                )
                enriched.append(item)
            return enriched

        mock_batch_score.side_effect = fake_batch_score

        jobs_payload = [
            {
                "id": f"job-{i}",
                "title": f"Engineer {i}",
                "company": "TestCorp",
                "description": "Python FastAPI developer",
            }
            for i in range(20)
        ]
        response = self.client.post(
            "/api/score-jobs",
            json={
                "resume_text": "Python FastAPI engineer",
                "jobs": jobs_payload,
                "max_to_score": 99,
            },
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["scoring_mode"], "llm_plus_embeddings")
        self.assertEqual(len(data["results"]), 20)
        top = data["results"][0]
        self.assertEqual(top["id"], "job-19")
        self.assertEqual(top["match_score"], 92)
        self.assertEqual(top["cosine_similarity"], 1.0)
        self.assertEqual(top["why_it_fits"], ["Strong Python/FastAPI match"])
        self.assertEqual(top["skill_gaps"], ["Kubernetes"])
        self.assertIn("FastAPI", top["tailored_pitch"])
        self.assertIn("Subject:", top["recruiter_message"])

    @patch("server.scorer.batch_score_jobs")
    @patch("server.embeddings.embed_resume", side_effect=RuntimeError("offline"))
    def test_score_jobs_profile_fallback_and_embedding_failure(
        self, mock_embed_resume, mock_batch_score
    ):
        """Verify profile fallback resume and 0.5 similarity fallback when embeddings fail."""
        from candidate_profile import CandidateProfile

        profile = CandidateProfile(
            full_name="Joel Test",
            current_title="Backend Python Engineer",
            default_cover_letter="Built FastAPI and pgvector systems.",
        )

        def fake_batch_score(resume_text, jobs, max_to_score=5):
            self.assertIn("Backend Python Engineer", resume_text)
            self.assertIn("FastAPI and pgvector", resume_text)
            self.assertEqual(max_to_score, 5)
            self.assertEqual(jobs[0]["similarity"], 0.5)
            item = dict(jobs[0])
            item.update(
                {
                    "match_score": 78,
                    "why_it_fits": ["Profile fallback match"],
                    "skill_gaps": [],
                    "tailored_pitch": "Pitch",
                    "recruiter_message": "Message",
                }
            )
            return [item]

        mock_batch_score.side_effect = fake_batch_score

        with patch("candidate_profile.load_profile", return_value=profile):
            response = self.client.post(
                "/api/score-jobs",
                json={
                    "resume_text": "",
                    "jobs": [
                        {
                            "id": "job-offline",
                            "title": "Python AI Engineer",
                            "company": "OfflineCo",
                            "description": "RAG and FastAPI",
                        }
                    ],
                },
            )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["scoring_mode"], "llm_plus_embeddings")
        self.assertEqual(data["results"][0]["cosine_similarity"], 0.5)
        self.assertEqual(data["results"][0]["match_score"], 78)

    @patch("server.embeddings.generate_embeddings_batch")
    @patch("server.embeddings.embed_resume")
    def test_score_jobs_zero_vector_safe(self, mock_embed_resume, mock_embed_batch):
        """Verify zero-vectors are handled safely without ZeroDivisionError."""
        mock_embed_resume.return_value = [0.0, 0.0, 0.0]
        mock_embed_batch.return_value = [[0.0, 0.0, 0.0]]

        with patch("server.scorer._call_llm", return_value=""):
            response = self.client.post(
                "/api/score-jobs",
                json={
                    "resume_text": "Python engineer",
                    "jobs": [
                        {
                            "id": "job-zero",
                            "title": "Engineer",
                            "company": "ZeroCo",
                            "description": "Backend",
                        }
                    ],
                },
            )

        self.assertEqual(response.status_code, 200)
        result = response.json()["results"][0]
        self.assertEqual(result["cosine_similarity"], 0.0)
        self.assertEqual(result["match_score"], 0)

    def test_embeddings_low_ram_cloud_avoids_fastembed(self):
        """Verify RENDER=true avoids loading ONNX FastEmbed and generates 768-d vectors."""
        import embeddings as emb_mod

        with patch.dict(os.environ, {"RENDER": "true"}, clear=False), \
             patch.object(emb_mod, "_get_gemini_client", return_value=None), \
             patch.object(emb_mod, "_get_fastembed", side_effect=AssertionError("Must not load FastEmbed on Render")):
            v1 = emb_mod.embed_resume("Python FastAPI RAG Docker pytest")
            v2 = emb_mod.generate_embeddings_batch(["Python FastAPI Engineer Docker", "Chef Pastry Baker"])

        self.assertEqual(len(v1), 768)
        self.assertEqual(len(v2), 2)
        self.assertEqual(len(v2[0]), 768)
        dot_match = sum(a * b for a, b in zip(v1, v2[0]))
        dot_miss = sum(a * b for a, b in zip(v1, v2[1]))
        self.assertGreater(dot_match, dot_miss)

    def test_gemini_model_config_and_768d_embeddings(self):
        """Verify active Gemini model IDs, batched embed_content, and 768-dim output_dimensionality."""
        from config import Config
        import embeddings as emb_mod

        self.assertEqual(Config.LLM_MODEL, "gemini-3.5-flash-lite")
        self.assertEqual(Config.GEMINI_EMBEDDING_MODEL, "gemini-embedding-2")
        self.assertEqual(Config.EMBEDDING_DIMENSIONS, 768)

        mock_gemini = MagicMock()
        emb1 = MagicMock(values=[0.01] * 768)
        emb2 = MagicMock(values=[0.02] * 768)
        emb3 = MagicMock(values=[0.03] * 768)
        mock_gemini.models.embed_content.side_effect = [
            MagicMock(embeddings=[emb1]),
            MagicMock(embeddings=[emb2, emb3]),
        ]

        with patch.dict(os.environ, {"EMBEDDING_PROVIDER": "gemini"}, clear=False), \
             patch.object(emb_mod, "_get_gemini_client", return_value=mock_gemini):
            single_vec = emb_mod.generate_embedding("Senior Python Backend Engineer")
            batch_vecs = emb_mod.generate_embeddings_batch(
                ["FastAPI role", "   ", "Pgvector role"],
                delay_between_batches=0,
            )

        self.assertEqual(len(single_vec), 768)
        self.assertEqual(len(batch_vecs), 3)
        self.assertEqual(batch_vecs[0], [0.02] * 768)
        self.assertEqual(batch_vecs[1], [0.0] * 768)
        self.assertEqual(batch_vecs[2], [0.03] * 768)
        # 1 single call + 1 chunked batch call (not 1 call per text)
        self.assertEqual(mock_gemini.models.embed_content.call_count, 2)

        for call in mock_gemini.models.embed_content.call_args_list:
            self.assertEqual(call.kwargs["model"], "gemini-embedding-2")
            self.assertEqual(call.kwargs["config"].output_dimensionality, 768)

        batch_call_contents = mock_gemini.models.embed_content.call_args_list[1].kwargs["contents"]
        self.assertEqual(len(batch_call_contents), 2)

    def test_embedding_provider_pinning_and_job_prefix_helper(self):
        """Verify EMBEDDING_PROVIDER pinning prevents silent vector space drift."""
        import embeddings as emb_mod

        formatted = emb_mod.format_job_for_embedding(
            title="Backend Engineer",
            company="Acme",
            description="Python FastAPI",
        )
        self.assertTrue(formatted.startswith(emb_mod.JOB_EMBEDDING_PREFIX))
        self.assertIn("Backend Engineer Acme Python FastAPI", formatted)

        with patch.dict(os.environ, {"EMBEDDING_PROVIDER": "gemini"}, clear=False), \
             patch.object(emb_mod, "_get_gemini_client", return_value=None):
            with self.assertRaises(RuntimeError):
                emb_mod.generate_embedding("Python engineer")

        with patch.dict(os.environ, {"EMBEDDING_PROVIDER": "lightweight"}, clear=False), \
             patch.object(emb_mod, "_get_fastembed", side_effect=AssertionError("Must not load FastEmbed")):
            vec = emb_mod.generate_embedding("Python engineer")
        self.assertEqual(len(vec), 768)

        with patch.dict(os.environ, {"EMBEDDING_PROVIDER": "invalid_provider"}, clear=False):
            with self.assertRaises(ValueError):
                emb_mod.get_embedding_provider()

    def test_scorer_uses_active_gemini_llm_model(self):
        """Verify scorer._call_llm falls back to gemini-3.5-flash-lite with JSON mode."""
        import scorer

        mock_gemini = MagicMock()
        mock_gemini.models.generate_content.return_value = MagicMock(text='{"match_score": 88}')

        with patch.object(scorer, "_get_groq_client", return_value=None), \
             patch.object(scorer, "_get_gemini_client", return_value=mock_gemini):
            raw = scorer._call_llm("Evaluate resume fit")

        self.assertEqual(raw, '{"match_score": 88}')
        mock_gemini.models.generate_content.assert_called_once()
        call_kwargs = mock_gemini.models.generate_content.call_args.kwargs
        self.assertEqual(call_kwargs["model"], "gemini-3.5-flash-lite")
        self.assertEqual(call_kwargs["contents"], "Evaluate resume fit")
        self.assertEqual(call_kwargs["config"].response_mime_type, "application/json")

    def test_llm_client_handles_none_text_and_429_retries(self):
        """Verify None Gemini response.text never raises AttributeError and 429 retries work."""
        import llm_client
        import scorer

        mock_gemini = MagicMock()
        mock_gemini.models.generate_content.return_value = MagicMock(text=None)

        with patch.object(scorer, "_get_groq_client", return_value=None), \
             patch.object(scorer, "_get_gemini_client", return_value=mock_gemini):
            raw = scorer._call_llm("Evaluate resume fit")
            fit = scorer.score_job_fit("Python resume", "SWE", "Acme", "FastAPI", 0.72)

        self.assertEqual(raw, "")
        self.assertEqual(fit["match_score"], 72)

        rate_limit_err = RuntimeError("429 Too Many Requests")
        mock_gemini_retry = MagicMock()
        mock_gemini_retry.models.generate_content.side_effect = [
            rate_limit_err,
            MagicMock(text="Recovered answer"),
        ]
        with patch("llm_client.time.sleep") as mock_sleep:
            out = llm_client.call_llm(
                "Question?",
                groq_client=None,
                gemini_client=mock_gemini_retry,
                max_retries=2,
                base_delay=0.1,
            )
        self.assertEqual(out, "Recovered answer")
        self.assertEqual(mock_gemini_retry.models.generate_content.call_count, 2)
        mock_sleep.assert_called_once_with(0.1)

    def test_batch_score_jobs_bounded_concurrency_and_order(self):
        """Verify batch_score_jobs runs up to 3 concurrent workers and preserves input order."""
        import threading
        import time
        import scorer

        lock = threading.Lock()
        active = 0
        max_seen = 0

        def fake_score_fit(resume_text, job_title, job_company, job_description, cosine_similarity):
            nonlocal active, max_seen
            with lock:
                active += 1
                max_seen = max(max_seen, active)
            time.sleep(0.03)
            with lock:
                active -= 1
            return {
                "match_score": int(cosine_similarity * 100),
                "why_it_fits": [f"Fit for {job_title}"],
                "skill_gaps": [],
                "tailored_pitch": f"Pitch {job_title}",
                "recruiter_message": "Msg",
            }

        jobs = [
            {"id": f"j-{i}", "title": f"Role {i}", "company": "Co", "description": "Desc", "similarity": 0.9 - i * 0.1}
            for i in range(6)
        ]

        with patch.object(scorer, "score_job_fit", side_effect=fake_score_fit):
            results = scorer.batch_score_jobs("Resume", jobs, max_to_score=4)

        self.assertEqual([r["id"] for r in results], [f"j-{i}" for i in range(6)])
        self.assertLessEqual(max_seen, 3)
        self.assertGreaterEqual(max_seen, 2)
        self.assertEqual(results[0]["tailored_pitch"], "Pitch Role 0")
        self.assertEqual(results[3]["tailored_pitch"], "Pitch Role 3")
        # Items >= max_to_score use fallback scoring without LLM calls
        self.assertEqual(results[4]["tailored_pitch"], "")
        self.assertEqual(results[5]["tailored_pitch"], "")

    def test_ssrf_blocking_on_auto_apply_and_email_apply(self):
        """Verify /api/auto-apply and /api/email/apply reject unsafe local/metadata URLs with 400."""
        unsafe_urls = [
            "http://127.0.0.1:8000/admin",
            "http://169.254.169.254/latest/meta-data/",
            "http://192.168.1.50/internal",
        ]
        with patch("auto_applier.engine.run_auto_apply", side_effect=AssertionError("Must not launch Playwright on unsafe URL")):
            for url in unsafe_urls:
                resp_auto = self.client.post("/api/auto-apply", json={"job_url": url})
                self.assertEqual(resp_auto.status_code, 400)
                self.assertIn("Restricted or invalid target URL", resp_auto.json()["detail"])

                resp_email = self.client.post("/api/email/apply", json={"job_url": url})
                self.assertEqual(resp_email.status_code, 400)
                self.assertIn("Restricted or invalid target URL", resp_email.json()["detail"])

    def test_screenshot_blocks_sibling_directory_prefix_bypass(self):
        """Verify get_screenshot rejects sibling directories sharing the apply_screenshots prefix."""
        from fastapi import HTTPException
        import server as srv

        backend_dir = os.path.dirname(os.path.abspath(__file__))
        sibling_dir = os.path.join(backend_dir, "apply_screenshots_evil")
        os.makedirs(sibling_dir, exist_ok=True)
        evil_file = os.path.join(sibling_dir, "secret.png")
        try:
            with open(evil_file, "wb") as f:
                f.write(b"fake-png")

            with self.assertRaises(HTTPException) as ctx:
                srv.get_screenshot(os.path.join("..", "apply_screenshots_evil", "secret.png"))
            self.assertEqual(ctx.exception.status_code, 403)
        finally:
            if os.path.exists(evil_file):
                os.remove(evil_file)
            if os.path.isdir(sibling_dir):
                os.rmdir(sibling_dir)

    def test_api_auth_token_enforcement(self):
        """Verify API_AUTH_TOKEN protects sensitive endpoints when set while exempting /api/health and OPTIONS."""
        # Unset -> open in local dev mode
        with patch.dict(os.environ, {"API_AUTH_TOKEN": ""}, clear=False):
            open_resp = self.client.get("/api/profile/status")
            self.assertEqual(open_resp.status_code, 200)

        # Set -> enforced via Bearer or X-API-Key, except /api/health and OPTIONS preflight
        with patch.dict(os.environ, {"API_AUTH_TOKEN": "super-secret-token"}, clear=False):
            self.assertEqual(self.client.get("/api/health").status_code, 200)

            preflight = self.client.options(
                "/api/scrape-url",
                headers={
                    "Origin": "https://joelaah.github.io",
                    "Access-Control-Request-Method": "POST",
                },
            )
            self.assertEqual(preflight.status_code, 200)

            for method, path, body in (
                ("GET", "/api/profile/status", None),
                ("GET", "/api/email/status", None),
                ("POST", "/api/auto-apply", {"job_url": "https://example.com/jobs/1"}),
                ("POST", "/api/scrape-url", {"url": "https://example.com/careers"}),
            ):
                unauth = self.client.request(method, path, json=body)
                self.assertEqual(unauth.status_code, 401, f"Expected 401 for unauthenticated {path}")

                wrong = self.client.request(
                    method, path, json=body, headers={"Authorization": "Bearer wrong-token"}
                )
                self.assertEqual(wrong.status_code, 401, f"Expected 401 for wrong token on {path}")

            bearer_ok = self.client.get(
                "/api/profile/status",
                headers={"Authorization": "Bearer super-secret-token"},
            )
            self.assertEqual(bearer_ok.status_code, 200)

            apikey_ok = self.client.get(
                "/api/email/status",
                headers={"X-API-Key": "super-secret-token"},
            )
            self.assertEqual(apikey_ok.status_code, 200)


if __name__ == "__main__":
    unittest.main()
