# Yapay Zekâ Destekli Kariyer Gelişim Platformu (Full-Stack Demo)

**Ekip:** Umut Polat Güler & Eray Aksoy  
**Mimari:** FastAPI (Async) + PostgreSQL/pgvector (HNSW) + Gemini Embedding API (`gemini-embedding-001`, 384-dim) + Redis/Celery + Next.js 14 (App Router) + 0–5 LLM-as-a-Judge

## Proje Yapısı

- `backend/` — FastAPI Async API, HS256 JWT + RBAC, `202 Accepted` kuyruk akışı, `Rubric-RAG (Gemini Embedding + pgvector HNSW)` + `0–5 LLM-as-a-Judge`, `Redis ZSET` oyunlaştırma, Celery worker (`app/workers/`) ve testler (`tests/`).
- `frontend/` — Next.js 14 + TypeScript + Tailwind CSS arayüzü (Vaka Havuzu, Şeffaf 0–5 AI Stüdyo, Kademeli İpucu Asistanı, Portföy & Radar, Redis ZSET Liderlik, B2B Şirket Paneli, B2B2C Üniversite Paneli).
- `analytics/` — Pilot saha anketi için Kano Modeli (`CS+` / `CS-`) analiz betiği (`kano_analysis.py`) ve örnek CSV.
- `load_tests/` — Yarışma piki eşzamanlı yük testi (`locustfile.py`).
- `docker-compose.yml` — Tüm servisleri (`postgres/pgvector`, `redis`, `backend`, `worker`, `frontend`) tek komutla ayağa kaldırır.

## Hızlı Çalıştırma (Docker Compose)

```bash
docker compose up --build
```

- **Next.js Frontend:** `http://localhost:3001`
- **FastAPI Swagger Docs:** `http://localhost:8000/docs`
- **Sağlık & Aktif Embedding Kontrolü:** `http://localhost:8000/health`

## Gerçek Semantik Embedding (Gemini API) ile Çalıştırma

Proje kök klasöründe `.env.example` dosyasını `.env` olarak kopyalayıp Google AI Studio'dan aldığınız anahtarı yazın:

```env
GEMINI_API_KEY=AIza...
EMBEDDING_PROVIDER=auto
GEMINI_EMBEDDING_MODEL=gemini-embedding-001
# İsteğe bağlı: 0-5 LLM-as-a-Judge'ı da Gemini yapmak için:
# LLM_PROVIDER=gemini
```

Ardından mevcut hash tabanlı rubrik vektörlerini temizleyip PostgreSQL + pgvector (HNSW) üzerinde gerçek 384-boyutlu Gemini vektörleriyle yeniden başlatın:

```bash
docker compose down -v
docker compose up --build
```

> Alternatif olarak veritabanını sıfırlamadan `POST /api/v1/admin/reindex-embeddings` (şirket veya üniversite JWT token'ı ile) çağrılarak mevcut tüm rubrik vektörleri Gemini ile güncellenebilir.

## Testler ve Veri Analizi

```bash
# Backend birim ve entegrasyon testleri
cd backend && PYTHONPATH=. python3 -m unittest discover -s tests -v

# Kano modeli CS+ / CS- analizi
python3 analytics/kano_analysis.py

# Yük testi (backend çalışırken)
locust -f load_tests/locustfile.py --host=http://localhost:8000
```
