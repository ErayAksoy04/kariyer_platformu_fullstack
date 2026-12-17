"""
Locust Yük Testi (Hafta 4: 7-14 Aralık sprinti için)
Yarışma anlarında eşzamanlı gönderimleri (HTTP 202 kuyruk) ve Redis ZSET liderlik okumalarını test eder.
Çalıştırma: locust -f load_tests/locustfile.py --host=http://localhost:8000
"""

from locust import HttpUser, between, task


class CompetitionStudentUser(HttpUser):
    wait_time = between(0.5, 2.0)

    @task(3)
    def view_leaderboard_zset(self):
        self.client.get("/api/v1/leaderboard")

    @task(2)
    def list_cases(self):
        self.client.get("/api/v1/cases")

    @task(1)
    def submit_competition_case(self):
        payload = {
            "user_id": "u-demo",
            "case_id": "case-flash-sale-db",
            "answer_text": (
                "1. Redis Lua ile atomik stok kontrolü ve DECR kullanarak overselling sıfırlanır. "
                "2. 5 dk TTL rezervasyon ve asenkron Celery kuyruğu ile DB yazımı ayrılır. "
                "3. Rate limit ve Redis ZSET ile PostgreSQL connection pool korunur. "
                "4. AOF persistence ve uzlaştırma (reconciliation) job ile p95 < 200 ms sağlanır."
            ),
            "hints_used": 0,
        }
        with self.client.post("/api/v1/submissions", json=payload, catch_response=True) as resp:
            if resp.status_code == 202:
                resp.success()
            else:
                resp.failure(f"Beklenen 202, gelen {resp.status_code}")
