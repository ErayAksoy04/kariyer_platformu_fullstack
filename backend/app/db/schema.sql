-- PostgreSQL 16 + pgvector (HNSW) Veritabanı Şeması
-- Proje: Yapay Zekâ Destekli Kariyer Gelişim Platformu (Umut Polat Güler & Eray Aksoy)

CREATE EXTENSION IF NOT EXISTS vector;

-- Kullanıcılar (Öğrenci, Şirket, Üniversite Yöneticisi) + JWT Kimlik Doğrulama
CREATE TABLE IF NOT EXISTS users (
    id VARCHAR(64) PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(160) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(24) NOT NULL DEFAULT 'student' CHECK (role IN ('student', 'company', 'university')),
    university VARCHAR(120),
    department VARCHAR(120),
    plan_tier VARCHAR(20) NOT NULL DEFAULT 'freemium' CHECK (plan_tier IN ('freemium', 'pro', 'enterprise')),
    xp INTEGER NOT NULL DEFAULT 0,
    avg_score NUMERIC(3, 1) NOT NULL DEFAULT 0.0,
    solved_count INTEGER NOT NULL DEFAULT 0,
    streak_days INTEGER NOT NULL DEFAULT 0,
    academy_approved BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Çok Disiplinli ve Şirket Sponsorlu İş Vakaları
CREATE TABLE IF NOT EXISTS cases (
    id VARCHAR(64) PRIMARY KEY,
    title VARCHAR(200) NOT NULL,
    category VARCHAR(80) NOT NULL,
    difficulty VARCHAR(24) NOT NULL CHECK (difficulty IN ('Başlangıç', 'Orta', 'İleri')),
    xp_reward INTEGER NOT NULL DEFAULT 300,
    is_sponsored BOOLEAN NOT NULL DEFAULT FALSE,
    sponsor_company VARCHAR(120),
    is_competition BOOLEAN NOT NULL DEFAULT FALSE,
    summary TEXT NOT NULL,
    description TEXT NOT NULL,
    goals JSONB NOT NULL DEFAULT '[]'::jsonb,
    hints JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Şeffaf 0-5 Rubrik Kriterleri ve Rubric-RAG Vektör Gömüleri (pgvector HNSW)
CREATE TABLE IF NOT EXISTS rubric_criteria (
    id VARCHAR(64) PRIMARY KEY,
    case_id VARCHAR(64) NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    name VARCHAR(140) NOT NULL,
    weight_pct INTEGER NOT NULL CHECK (weight_pct > 0 AND weight_pct <= 100),
    description TEXT NOT NULL,
    scale_anchors JSONB NOT NULL DEFAULT '{}'::jsonb,
    keywords JSONB NOT NULL DEFAULT '[]'::jsonb,
    embedding vector(384)
);

CREATE INDEX IF NOT EXISTS idx_rubric_criteria_embedding_hnsw
    ON rubric_criteria
    USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

-- Asenkron Öğrenci Gönderimleri ve 0-5 LLM-as-a-Judge Çıktıları
CREATE TABLE IF NOT EXISTS submissions (
    task_id VARCHAR(64) PRIMARY KEY,
    user_id VARCHAR(64) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    case_id VARCHAR(64) NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    answer_text TEXT NOT NULL,
    hints_used INTEGER NOT NULL DEFAULT 0,
    status VARCHAR(24) NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'processing', 'completed', 'failed')),
    overall_score NUMERIC(3, 1) CHECK (overall_score >= 0.0 AND overall_score <= 5.0),
    rubric_result JSONB,
    xp_awarded INTEGER NOT NULL DEFAULT 0,
    latency_ms INTEGER,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

-- Oyunlaştırma Rozetleri
CREATE TABLE IF NOT EXISTS user_badges (
    id SERIAL PRIMARY KEY,
    user_id VARCHAR(64) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    badge_code VARCHAR(48) NOT NULL,
    unlocked_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, badge_code)
);

-- B2B Şirket Mülakat Davetleri
CREATE TABLE IF NOT EXISTS interview_invites (
    id SERIAL PRIMARY KEY,
    company_name VARCHAR(120) NOT NULL,
    candidate_user_id VARCHAR(64) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    case_id VARCHAR(64) NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    rubric_score NUMERIC(3, 1) NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'sent',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
