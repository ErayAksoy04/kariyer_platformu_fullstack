"""
Birim ve Entegrasyon Testleri:
- HS256 JWT kayıt, giriş, /auth/me ve RBAC (student / company / university) koruması
- FastAPI Async 202 Accepted asenkron kuyruk akışı ve Celery worker .delay() tetiklemesi
- Gemini Embedding API (gemini-embedding-001, 384-dim + L2 normalizasyon) ve hata durumunda fallback
- Gemini LLM-as-a-Judge 503 retry + yedek model geçişi
- Freemium / Pro kota kontrolü (HTTP 402 Payment Required + Pro yükseltme)
- 0-5 Rubrik ölçeği sınır doğrulaması, 1.0 altı ilgisiz yanıta 0 XP kuralı ve Redis ZSET liderlik sıralaması
"""

import json
import unittest
from unittest.mock import MagicMock, patch
import numpy as np
from fastapi.testclient import TestClient

from app import main as app_main
from app.config import Settings
from app.seed import get_seed_cases
from app.services import rubric_rag
from app.services.gamification import gamification_engine
from app.workers import tasks as worker_tasks


class TestKariyerPlatformuAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app_main.app)

    def _login(self, email: str, password: str = "demo1234") -> str:
        resp = self.client.post("/api/v1/auth/login", json={"email": email, "password": password})
        self.assertEqual(resp.status_code, 200)
        return resp.json()["access_token"]

    def test_health_endpoint(self):
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["auth"], "jwt-hs256+rbac")
        self.assertIn("pgvector", body["rag_backend"])
        self.assertIn("embedding_backend", body)
        self.assertIn("freemium_limit", body)

    def test_gemini_embedding_api_and_l2_normalization(self):
        rubric_rag._cached_gemini_embedding.cache_clear()
        gemini_settings = Settings(
            gemini_api_key="test-gemini-key",
            embedding_provider="auto",
            gemini_embedding_model="gemini-embedding-001",
            embedding_dim=384,
        )
        raw_values = [3.0, 4.0] + [0.0] * 382
        fake_resp = MagicMock()
        fake_resp.json.return_value = {"embedding": {"values": raw_values}}
        fake_resp.raise_for_status.return_value = None

        with patch.object(rubric_rag, "settings", gemini_settings), patch.object(
            rubric_rag.httpx, "post", return_value=fake_resp
        ) as mock_post:
            self.assertEqual(rubric_rag.get_active_embedding_backend(), "gemini:gemini-embedding-001(384)")
            vec = rubric_rag.compute_text_embedding(
                "Asenkron ödeme kuyruğu ve idempotency",
                dim=384,
                task_type="RETRIEVAL_DOCUMENT",
            )
            self.assertEqual(vec.shape, (384,))
            self.assertAlmostEqual(float(np.linalg.norm(vec)), 1.0, places=5)
            self.assertAlmostEqual(float(vec[0]), 0.6, places=5)
            self.assertAlmostEqual(float(vec[1]), 0.8, places=5)
            # Gemini aktifken format_rag_similarity ham kosinüsü korur
            self.assertEqual(rubric_rag.format_rag_similarity(0.42), 0.42)

            mock_post.assert_called_once()
            self.assertEqual(
                mock_post.call_args.args[0],
                "https://generativelanguage.googleapis.com/v1beta/models/gemini-embedding-001:embedContent",
            )
            self.assertEqual(mock_post.call_args.kwargs["headers"]["x-goog-api-key"], "test-gemini-key")
            self.assertEqual(mock_post.call_args.kwargs["json"]["outputDimensionality"], 384)
            self.assertEqual(mock_post.call_args.kwargs["json"]["taskType"], "RETRIEVAL_DOCUMENT")

    def test_gemini_embedding_fallback_on_error(self):
        rubric_rag._cached_gemini_embedding.cache_clear()
        gemini_settings = Settings(
            gemini_api_key="test-gemini-key",
            embedding_provider="gemini",
            embedding_dim=384,
        )
        with patch.object(rubric_rag, "settings", gemini_settings), patch.object(
            rubric_rag.httpx, "post", side_effect=RuntimeError("API unreachable")
        ):
            vec = rubric_rag.compute_text_embedding("Redis ZSET liderlik sıralaması", dim=384)
            self.assertEqual(vec.shape, (384,))
            self.assertAlmostEqual(float(np.linalg.norm(vec)), 1.0, places=5)

    def test_gemini_judge_retries_on_503_and_succeeds(self):
        gemini_settings = Settings(
            gemini_api_key="test-gemini-key",
            llm_provider="gemini",
            gemini_llm_model="gemini-3.5-flash-lite",
            gemini_fallback_llm_model="gemini-4-hydrogen",
        )
        case = get_seed_cases()[0]
        resp_503 = MagicMock(status_code=503)
        ok_payload = {
            "criteria": [{"criterion_id": c.id, "score": 4.5, "matched_concepts": ["kuyruk"], "missing_concepts": []} for c in case.rubric],
            "strengths": ["Asenkron kuyruk mimarisi güçlü."],
            "gaps": [],
            "next_step_advice": "Mükemmel.",
        }
        resp_ok = MagicMock(status_code=200)
        resp_ok.raise_for_status.return_value = None
        resp_ok.json.return_value = {"candidates": [{"content": {"parts": [{"text": json.dumps(ok_payload)}]}}]}

        with patch.object(rubric_rag, "settings", gemini_settings), patch.object(
            rubric_rag.time, "sleep", return_value=None
        ), patch.object(rubric_rag.httpx, "post", side_effect=[resp_503, resp_503, resp_ok]) as mock_post:
            res = rubric_rag._call_gemini_judge(case, "FastAPI 202 kuyruk ve idempotency çözümü", 0.88)
            self.assertEqual(mock_post.call_count, 3)
            self.assertEqual(res["model"], "gemini:gemini-4-hydrogen (0-5 scale)")
            self.assertEqual(res["overall_score"], 4.5)

    def test_zero_xp_and_no_badges_for_offtopic_score(self):
        self.assertEqual(gamification_engine.calculate_xp(450, 0.0, 0, is_pro=False), 0)
        self.assertEqual(gamification_engine.calculate_xp(450, 0.9, 0, is_pro=True), 0)
        self.assertEqual(gamification_engine.evaluate_new_badges(set(), 0.0, 0, True, True), [])

    def test_freemium_quota_402_and_pro_upgrade(self):
        reg = self.client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Kota Test Öğrenci",
                "email": "kota@itu.edu.tr",
                "password": "gucluPassword123",
                "role": "student",
                "university": "İTÜ",
                "department": "Bilgisayar Müh.",
            },
        )
        self.assertEqual(reg.status_code, 201)
        token = reg.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        payload = {
            "case_id": "case-fintech-queue",
            "answer_text": "FastAPI 202 kuyruk, Redis/Celery worker, Idempotency-Key ve DLQ ile p95 < 200 ms.",
            "hints_used": 0,
        }
        # 3 ücretsiz gönderim başarılı olmalı
        for _ in range(3):
            r = self.client.post("/api/v1/submissions", json=payload, headers=headers)
            self.assertEqual(r.status_code, 202)

        # 4. gönderim HTTP 402 Payment Required dönmeli
        r4 = self.client.post("/api/v1/submissions", json=payload, headers=headers)
        self.assertEqual(r4.status_code, 402)

        # Pro yükseltme sonrası sınırsız gönderim açılmalı
        up = self.client.post("/api/v1/billing/upgrade", headers=headers)
        self.assertEqual(up.status_code, 200)
        self.assertTrue(up.json()["unlimited"])
        self.assertEqual(up.json()["plan_tier"], "pro")

        r5 = self.client.post("/api/v1/submissions", json=payload, headers=headers)
        self.assertEqual(r5.status_code, 202)

    def test_auth_register_login_and_me(self):
        reg = self.client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Yeni Öğrenci",
                "email": "yeni@itu.edu.tr",
                "password": "gucluPassword123",
                "role": "student",
                "university": "İTÜ",
                "department": "Bilgisayar Müh.",
            },
        )
        self.assertEqual(reg.status_code, 201)
        token = reg.json()["access_token"]
        self.assertEqual(reg.json()["user"]["role"], "student")

        bad_login = self.client.post("/api/v1/auth/login", json={"email": "yeni@itu.edu.tr", "password": "yanlis"})
        self.assertEqual(bad_login.status_code, 401)

        me = self.client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["email"], "yeni@itu.edu.tr")

    def test_rbac_company_and_university_protection(self):
        student_token = self._login("ogrenci@itu.edu.tr")
        company_token = self._login("ik@paycore.com")
        uni_token = self._login("kariyer@itu.edu.tr")

        case_payload = {
            "title": "Mikroservis SLO ve Dağıtık İzleme Tasarımı",
            "sponsor_company": "PayCore Finans",
            "category": "Yazılım & Mimari",
            "difficulty": "Orta",
            "description": "15 mikroservisten oluşan ödeme platformunda p95 gecikmesini izleyip kök neden analizi yapan OpenTelemetry mimarisi kurun.",
        }

        forbidden = self.client.post(
            "/api/v1/company/cases",
            json=case_payload,
            headers={"Authorization": f"Bearer {student_token}"},
        )
        self.assertEqual(forbidden.status_code, 403)

        created = self.client.post(
            "/api/v1/company/cases",
            json=case_payload,
            headers={"Authorization": f"Bearer {company_token}"},
        )
        self.assertEqual(created.status_code, 201)
        self.assertTrue(created.json()["is_sponsored"])

        approved = self.client.patch(
            "/api/v1/university/students/u4/approve",
            json={"approved": True},
            headers={"Authorization": f"Bearer {uni_token}"},
        )
        self.assertEqual(approved.status_code, 200)
        self.assertTrue(approved.json()["academy_approved"])

        reindex = self.client.post(
            "/api/v1/admin/reindex-embeddings",
            headers={"Authorization": f"Bearer {uni_token}"},
        )
        self.assertEqual(reindex.status_code, 200)
        self.assertGreater(reindex.json()["reindexed_criteria"], 0)

    def test_list_and_filter_cases(self):
        resp = self.client.get("/api/v1/cases")
        self.assertEqual(resp.status_code, 200)
        cases = resp.json()
        self.assertGreaterEqual(len(cases), 3)
        for case in cases:
            self.assertEqual(sum(c["weight_pct"] for c in case["rubric"]), 100)

    def test_async_202_submission_and_rubric_discrimination(self):
        student_token = self._login("ogrenci@itu.edu.tr")
        strong_answer = (
            "1. Asenkron Mimari:\nFastAPI stateless API gelen isteği doğrulayıp Redis/Celery kuyruğuna atar ve "
            "anında 202 Accepted döner. Worker konteynerleri yatay ölçeklenir.\n\n"
            "2. Veri Tutarlılığı:\nUnique Idempotency-Key ve atomik transaction ile çift çekim engellenir.\n\n"
            "3. Hata Yönetimi:\nCircuit Breaker, Exponential Backoff retry, rate limit ve Dead Letter Queue (DLQ) kurulur.\n\n"
            "4. Metrikler & Trade-off:\np95 gecikme < 200 ms, %99,95 SLO hedeflenir; maliyet ve nihai tutarlılık dengelenir."
        )
        weak_answer = "Sunucuları büyütürüz ve ödemeleri sırayla daha hızlı işleriz."

        r_strong = self.client.post(
            "/api/v1/submissions",
            json={"case_id": "case-fintech-queue", "answer_text": strong_answer, "hints_used": 0},
            headers={"Authorization": f"Bearer {student_token}"},
        )
        self.assertEqual(r_strong.status_code, 202)
        res_strong = self.client.get(f"/api/v1/submissions/{r_strong.json()['task_id']}").json()
        self.assertEqual(res_strong["status"], "completed")
        self.assertEqual(res_strong["user_id"], "u-demo")
        self.assertGreaterEqual(res_strong["overall_score"], 4.0)
        self.assertLessEqual(res_strong["overall_score"], 5.0)
        self.assertGreater(res_strong["xp_awarded"], 0)

        portfolio = self.client.get("/api/v1/portfolio/u-demo").json()
        self.assertGreaterEqual(len(portfolio["badges"]), 2)

        r_weak = self.client.post(
            "/api/v1/submissions",
            json={"user_id": "u4", "case_id": "case-fintech-queue", "answer_text": weak_answer, "hints_used": 2},
        )
        self.assertEqual(r_weak.status_code, 202)
        res_weak = self.client.get(f"/api/v1/submissions/{r_weak.json()['task_id']}").json()
        self.assertEqual(res_weak["status"], "completed")
        self.assertLess(res_weak["overall_score"], res_strong["overall_score"])

    def test_celery_dispatch_when_enabled(self):
        fake_task = MagicMock()
        celery_settings = Settings(use_celery=True)
        with patch.object(app_main, "settings", celery_settings), patch.object(
            worker_tasks, "evaluate_submission_task", fake_task
        ):
            resp = self.client.post(
                "/api/v1/submissions",
                json={
                    "user_id": "u1",
                    "case_id": "case-fintech-queue",
                    "answer_text": "FastAPI 202 kuyruk, Redis/Celery worker, Idempotency-Key ve DLQ ile p95 < 200 ms.",
                    "hints_used": 1,
                },
            )
            self.assertEqual(resp.status_code, 202)
            fake_task.delay.assert_called_once()

    def test_leaderboard_zset_ordering(self):
        resp = self.client.get("/api/v1/leaderboard")
        self.assertEqual(resp.status_code, 200)
        board = resp.json()
        self.assertGreaterEqual(len(board), 4)
        xps = [row["xp"] for row in board]
        self.assertEqual(xps, sorted(xps, reverse=True))


if __name__ == "__main__":
    unittest.main()
