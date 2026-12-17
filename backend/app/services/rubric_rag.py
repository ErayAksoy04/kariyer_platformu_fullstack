"""
Kademeli AI Değerlendirme Hattı:
1. Hafif Ön Filtreleme (uzunluk / içerik kontrolü)
2. Rubric-RAG (PostgreSQL + pgvector HNSW kosinüs benzerlik araması;
   GEMINI_API_KEY tanımlıysa gerçek 384-boyutlu Gemini semantik embedding,
   değilse çevrimdışı deterministik hash fallback)
3. 0-5 LLM-as-a-Judge Değerlendirmesi (503/429 otomatik retry + yedek model fallback)
"""

from functools import lru_cache
import hashlib
import json
import logging
import math
import re
import time
from typing import Tuple

import httpx
import numpy as np

from app.config import settings
from app.schemas import CaseSchema, CriterionScoreSchema

logger = logging.getLogger(__name__)

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"


def should_use_gemini_embeddings() -> bool:
    provider = (settings.embedding_provider or "auto").strip().lower()
    if provider == "hash":
        return False
    return provider in ("auto", "gemini") and bool(settings.gemini_api_key.strip())


def get_active_embedding_backend() -> str:
    if should_use_gemini_embeddings():
        return f"gemini:{settings.gemini_embedding_model}({settings.embedding_dim})"
    return f"local-hash-{settings.embedding_dim}-fallback"


def format_rag_similarity(avg_sim: float) -> float:
    """
    Gerçek Gemini semantik vektörlerinde ham kosinüs benzerliğini [0.0, 1.0] doğrudan döner;
    seyrek hash fallback'te ise okunabilir [0.55, 0.98] bandına ölçekler.
    """
    if should_use_gemini_embeddings():
        return round(max(0.0, min(1.0, float(avg_sim))), 3)
    return round(min(0.98, max(0.55, 0.58 + float(avg_sim) * 0.65)), 3)


def _l2_normalize(vec: np.ndarray) -> np.ndarray:
    norm = float(np.linalg.norm(vec))
    return vec / norm if norm > 0 else vec


def _compute_hash_embedding(text: str, dim: int = 384) -> np.ndarray:
    """
    Çevrimdışı / API anahtarı olmayan ortamlar için deterministik 384-boyutlu
    n-gram hash embedding fallback'i (pgvector HNSW vector(384) uyumlu).
    """
    vec = np.zeros(dim, dtype=np.float32)
    tokens = re.findall(r"[a-zA-ZçğıöşüÇĞİÖŞÜ0-9]+", text.lower())
    for tok in tokens:
        h = int(hashlib.sha256(tok.encode("utf-8")).hexdigest()[:8], 16)
        vec[h % dim] += 1.0
    return _l2_normalize(vec)


def _call_gemini_embedding_api(
    text: str, dim: int, task_type: str, model: str, api_key: str
) -> np.ndarray:
    """
    Google Gemini Embedding API (gemini-embedding-001) REST çağrısı.
    outputDimensionality=384 (Matryoshka) ile kısaltılan vektörler API tarafından
    L2-normalize edilmediği için pgvector kosinüs mesafesi öncesinde L2-normalize edilir.
    """
    url = f"{GEMINI_API_BASE}/models/{model}:embedContent"
    payload = {
        "model": f"models/{model}",
        "content": {"parts": [{"text": text}]},
        "taskType": task_type,
        "outputDimensionality": dim,
    }
    resp = httpx.post(
        url,
        headers={
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=15.0,
    )
    resp.raise_for_status()
    values = resp.json().get("embedding", {}).get("values")
    if not values or len(values) != dim:
        raise ValueError(f"Gemini embedding beklenen boyutta ({dim}) dönmedi.")
    vec = np.asarray(values, dtype=np.float32)
    return _l2_normalize(vec)


@lru_cache(maxsize=512)
def _cached_gemini_embedding(
    text: str, dim: int, task_type: str, model: str, api_key: str
) -> tuple[float, ...]:
    vec = _call_gemini_embedding_api(text=text, dim=dim, task_type=task_type, model=model, api_key=api_key)
    return tuple(float(x) for x in vec)


def compute_text_embedding(
    text: str, dim: int = 384, task_type: str = "RETRIEVAL_QUERY"
) -> np.ndarray:
    """
    pgvector HNSW vector(384) için L2-normalize 384-boyutlu metin vektörü üretir.
    - GEMINI_API_KEY tanımlıysa Gemini Embedding API (`gemini-embedding-001`) kullanır.
    - API anahtarı yoksa veya geçici ağ/kota hatası oluşursa yerel hash fallback'e düşer.
    """
    cleaned = (text or "").strip()
    if not cleaned:
        return np.zeros(dim, dtype=np.float32)

    if should_use_gemini_embeddings():
        try:
            cached = _cached_gemini_embedding(
                cleaned,
                dim,
                task_type,
                settings.gemini_embedding_model,
                settings.gemini_api_key.strip(),
            )
            return np.asarray(cached, dtype=np.float32)
        except Exception as exc:
            logger.warning("Gemini embedding çağrısı başarısız oldu, hash fallback kullanılıyor: %s", exc)

    return _compute_hash_embedding(cleaned, dim)


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0:
        return 0.0
    return float(np.dot(a, b) / denom)


def lightweight_prefilter(answer_text: str) -> Tuple[bool, str]:
    """Adım 2a: Gereksiz LLM maliyetini önleyen hafif ön filtreleme."""
    cleaned = answer_text.strip()
    words = cleaned.split()
    if len(words) < 5:
        return False, "Yanıt çok kısa; en az 5 kelimelik anlamlı bir çözüm yaklaşımı gerekli."
    unique_ratio = len(set(w.lower() for w in words)) / max(1, len(words))
    if len(words) > 20 and unique_ratio < 0.25:
        return False, "Tekrarlayan/anlamsız metin tespit edildi; lütfen özgün bir çözüm yazın."
    return True, "ok"


def retrieve_rubric_rag_context(case: CaseSchema, answer_text: str) -> Tuple[float, list[str]]:
    """
    Adım 2b: Rubric-RAG benzerlik araması.
    PostgreSQL + pgvector (HNSW) üzerinde yapılan cosine distance (<=>) sorgusunun
    aynı 384-boyutlu vektör uzayındaki karşılığını hesaplar.
    """
    ans_vec = compute_text_embedding(answer_text, settings.embedding_dim, task_type="RETRIEVAL_QUERY")
    sims = []
    matched_refs = []
    for crit in case.rubric:
        ref_text = f"{crit.name} {crit.description} {' '.join(crit.keywords)}"
        crit_vec = compute_text_embedding(ref_text, settings.embedding_dim, task_type="RETRIEVAL_DOCUMENT")
        sim = cosine_similarity(ans_vec, crit_vec)
        sims.append(sim)
        matched_refs.append(f"{crit.name} (cos={sim:.3f})")
    avg_sim = float(np.mean(sims)) if sims else 0.0
    return format_rag_similarity(avg_sim), matched_refs


def evaluate_with_heuristic_judge(case: CaseSchema, answer_text: str, rag_sim: float) -> dict:
    """
    0-5 Rubrik ölçeğinde deterministik, açıklanabilir değerlendirme motoru.
    LLM API anahtarı tanımlı değilken veya çevrimdışı testlerde birebir 0-5 JSON şeması üretir.
    """
    text = answer_text.strip()
    lower = text.lower()
    words = text.split()
    word_count = len(words)
    has_structure = bool(re.search(r"(\n\s*\d+[\.\)]|\n\s*[-•]|:\s*\n)", text)) or len(
        [ln for ln in text.splitlines() if len(ln.strip()) > 20]
    ) >= 3
    has_numbers = bool(re.search(r"(\d+\s*(%|ms|sn|tl|rps|dk|gün|sprint|k|m)|\d+[,\.]\d+)", text, re.IGNORECASE))

    criteria_scores: list[CriterionScoreSchema] = []
    strengths: list[str] = []
    gaps: list[str] = []

    for crit in case.rubric:
        matched = [kw for kw in crit.keywords if kw.lower() in lower]
        missing = [kw for kw in crit.keywords if kw not in matched][:3]

        kw_ratio = min(1.0, len(matched) / max(3, math.ceil(len(crit.keywords) * 0.45)))
        depth_factor = min(1.0, word_count / 110.0)
        struct_bonus = 0.35 if has_structure else 0.0
        num_bonus = 0.25 if has_numbers else 0.0

        raw_score = 0.8 + kw_ratio * 2.9 + depth_factor * 0.9 + struct_bonus + num_bonus
        if word_count < 20:
            raw_score = min(raw_score, 1.4)
        elif word_count < 45:
            raw_score = min(raw_score, 2.6)

        score = round(max(0.0, min(5.0, raw_score)), 1)
        criteria_scores.append(
            CriterionScoreSchema(
                criterion_id=crit.id,
                name=crit.name,
                weight_pct=crit.weight_pct,
                score=score,
                matched_concepts=matched,
                missing_concepts=missing,
            )
        )
        if score >= 3.8:
            strengths.append(f"{crit.name} ({score}/5): {', '.join(matched[:3])} kavramları güçlü biçimde ele alınmış.")
        else:
            gaps.append(f"{crit.name} ({score}/5): '{', '.join(missing)}' boyutları eksik veya yüzeysel kalmış.")

    if has_structure:
        strengths.append("Çözüm numaralı başlıklar/maddeler halinde yapılandırılmış sunulmuş.")
    else:
        gaps.append("Yapısal Netlik: Çözümü Mimari, Risk ve Metrik başlıklarına bölmek puanı yükseltir.")

    if has_numbers:
        strengths.append("Sayısal metrik ve hedeflerle (%, ms, süre/maliyet) ölçülebilir gerekçelendirme yapılmış.")
    else:
        gaps.append("Ölçülebilirlik: Somut hedef metrikler (p95 ms, dönüşüm %, ROI eşiği) belirtilmemiş.")

    if not strengths:
        strengths.append("Temel problem odağı yakalanmış; teknik/stratejik derinlik artırılmalı.")
    if not gaps:
        gaps.append("Tüm rubrik boyutları yüksek düzeyde kapsandı; ek uç durum (edge-case) senaryosu ekleyebilirsiniz.")

    overall_score = round(sum(c.score * (c.weight_pct / 100.0) for c in criteria_scores), 1)
    tier = (
        "Üstün Başarı" if overall_score >= 4.4
        else "Güçlü Aday" if overall_score >= 3.6
        else "Gelişime Açık" if overall_score >= 2.5
        else "Temel Seviye"
    )
    advice = (
        "Güçlü ve ölçülebilir bir çözüm! Bu skorla şirket sponsorlu aday havuzunda öne çıkarsınız."
        if overall_score >= 4.2
        else "Eksik Analizi bölümündeki düşük puanlı kriterlere somut metrik ve trade-off ekleyerek yeniden değerlendirebilirsiniz."
    )

    return {
        "model": "llm-judge-rubric-0-5 (heuristic-local)",
        "rag_backend": f"postgresql-pgvector-hnsw ({get_active_embedding_backend()})",
        "rag_similarity": rag_sim,
        "overall_score": overall_score,
        "tier": tier,
        "criteria_scores": criteria_scores,
        "strengths": strengths,
        "gaps": gaps,
        "next_step_advice": advice,
    }


def evaluate_submission_pipeline(
    case: CaseSchema, answer_text: str, precomputed_rag_sim: float | None = None
) -> dict:
    """
    Tam Kademeli AI Değerlendirme Hattı:
    1) Hafif Ön Filtre
    2) Rubric-RAG (PostgreSQL/pgvector HNSW sonucu varsa onu, yoksa yerel kosinüs benzerliğini kullanır)
    3) 0-5 LLM-as-a-Judge (Gemini/OpenAI API yapılandırıldıysa canlı LLM + 503/429 retry, yoksa yerel 0-5 judge)
    """
    t0 = time.perf_counter()
    ok, reason = lightweight_prefilter(answer_text)
    if not ok:
        raise ValueError(reason)

    if precomputed_rag_sim is not None:
        rag_sim = precomputed_rag_sim
    else:
        rag_sim, _ = retrieve_rubric_rag_context(case, answer_text)

    if settings.llm_provider == "gemini" and settings.gemini_api_key.strip():
        try:
            result = _call_gemini_judge(case, answer_text, rag_sim)
        except Exception as exc:
            logger.warning("Gemini LLM-as-a-Judge hatası, yerel rubrik değerlendiriciye düşülüyor: %s", exc)
            result = evaluate_with_heuristic_judge(case, answer_text, rag_sim)
    elif settings.llm_provider == "openai" and settings.llm_api_key:
        try:
            result = _call_openai_judge(case, answer_text, rag_sim)
        except Exception:
            result = evaluate_with_heuristic_judge(case, answer_text, rag_sim)
    else:
        result = evaluate_with_heuristic_judge(case, answer_text, rag_sim)

    result["latency_ms"] = max(1, int((time.perf_counter() - t0) * 1000))
    return result


def _parse_judge_json(case: CaseSchema, data: dict, model_label: str, rag_sim: float) -> dict:
    by_id = {c["criterion_id"]: c for c in data.get("criteria", [])}
    criteria_scores = []
    for crit in case.rubric:
        item = by_id.get(crit.id, {})
        score = round(max(0.0, min(5.0, float(item.get("score", 2.5)))), 1)
        criteria_scores.append(
            CriterionScoreSchema(
                criterion_id=crit.id,
                name=crit.name,
                weight_pct=crit.weight_pct,
                score=score,
                matched_concepts=item.get("matched_concepts", []),
                missing_concepts=item.get("missing_concepts", []),
            )
        )
    overall = round(sum(c.score * (c.weight_pct / 100.0) for c in criteria_scores), 1)
    tier = (
        "Üstün Başarı" if overall >= 4.4
        else "Güçlü Aday" if overall >= 3.6
        else "Gelişime Açık" if overall >= 2.5
        else "Temel Seviye"
    )
    return {
        "model": model_label,
        "rag_backend": f"postgresql-pgvector-hnsw ({get_active_embedding_backend()})",
        "rag_similarity": rag_sim,
        "overall_score": overall,
        "tier": tier,
        "criteria_scores": criteria_scores,
        "strengths": data.get("strengths", []),
        "gaps": data.get("gaps", []),
        "next_step_advice": data.get("next_step_advice", ""),
    }


def _build_judge_prompt(case: CaseSchema, answer_text: str) -> str:
    rubric_desc = "\n".join(
        f"- {c.id} | {c.name} (%{c.weight_pct}): {c.description}" for c in case.rubric
    )
    return (
        f"Vaka: {case.title}\nAçıklama: {case.description}\n"
        f"0-5 Rubrik Kriterleri:\n{rubric_desc}\n\n"
        f"Öğrenci Yanıtı:\n{answer_text}\n\n"
        "Her kriteri kesinlikle 0.0 ile 5.0 arasında puanla ve sadece geçerli JSON döndür: "
        '{"criteria": [{"criterion_id": "...", "score": 4.2, "matched_concepts": [], "missing_concepts": []}], '
        '"strengths": ["..."], "gaps": ["..."], "next_step_advice": "..."}'
    )


def _call_gemini_judge(case: CaseSchema, answer_text: str, rag_sim: float) -> dict:
    """
    Gemini Structured JSON 0-5 LLM-as-a-Judge çağrısı.
    503/429 veya zaman aşımı durumunda kısa exponential backoff ile yeniden dener;
    gerekirse yedek Gemini modeline (GEMINI_FALLBACK_LLM_MODEL) geçiş yapar.
    """
    prompt = _build_judge_prompt(case, answer_text)
    primary_model = settings.gemini_llm_model
    fallback_model = settings.gemini_fallback_llm_model
    candidate_models = [primary_model, primary_model]
    if fallback_model and fallback_model != primary_model:
        candidate_models.append(fallback_model)

    last_exc: Exception | None = None
    for idx, model_name in enumerate(candidate_models):
        url = f"{GEMINI_API_BASE}/models/{model_name}:generateContent"
        try:
            resp = httpx.post(
                url,
                headers={
                    "x-goog-api-key": settings.gemini_api_key.strip(),
                    "Content-Type": "application/json",
                },
                json={
                    "systemInstruction": {
                        "parts": [
                            {
                                "text": "Sen 0-5 rubrik ölçeğiyle değerlendirme yapan tarafsız bir LLM-as-a-Judge uzmanısın. Yanıtın yalnızca geçerli Türkçe JSON olmalı."
                            }
                        ]
                    },
                    "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                    "generationConfig": {
                        "temperature": 0.1,
                        "responseMimeType": "application/json",
                    },
                },
                timeout=30.0,
            )
            if resp.status_code in (429, 503) and idx < len(candidate_models) - 1:
                logger.warning("Gemini %s geçici hata (%s), yeniden deneniyor...", model_name, resp.status_code)
                time.sleep(0.8 * (idx + 1))
                continue
            resp.raise_for_status()
            raw_text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            data = json.loads(raw_text)
            return _parse_judge_json(case, data, f"gemini:{model_name} (0-5 scale)", rag_sim)
        except Exception as exc:
            last_exc = exc
            if idx < len(candidate_models) - 1:
                time.sleep(0.8 * (idx + 1))
                continue
            raise
    if last_exc:
        raise last_exc
    raise RuntimeError("Gemini LLM-as-a-Judge yanıt üretemedi.")


def _call_openai_judge(case: CaseSchema, answer_text: str, rag_sim: float) -> dict:
    """OpenAI Structured JSON 0-5 LLM-as-a-Judge çağrısı."""
    prompt = _build_judge_prompt(case, answer_text)
    resp = httpx.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {settings.llm_api_key}"},
        json={
            "model": settings.llm_model,
            "response_format": {"type": "json_object"},
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": "Sen 0-5 rubrik ölçeğiyle değerlendirme yapan tarafsız bir LLM-as-a-Judge uzmanısın."},
                {"role": "user", "content": prompt},
            ],
        },
        timeout=25.0,
    )
    resp.raise_for_status()
    data = json.loads(resp.json()["choices"][0]["message"]["content"])
    return _parse_judge_json(case, data, f"openai:{settings.llm_model} (0-5 scale)", rag_sim)
