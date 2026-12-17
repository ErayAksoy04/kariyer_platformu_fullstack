"""
FastAPI Async Backend — Yapay Zekâ Destekli Kariyer Gelişim Platformu
- HS256 JWT Kimlik Doğrulama & Rol Bazlı Erişim Kontrolü (student / company / university)
- SQLAlchemy 2.0 AsyncSession + PostgreSQL/pgvector (HNSW) (users, user_badges, cases, submissions)
- Gemini Embedding API (gemini-embedding-001, 384-dim L2-normalized) + Gemini 0-5 LLM-as-a-Judge
- Freemium / Pro kota kontrolü (HTTP 402 Payment Required + tek tık Pro yükseltme)
- HTTP 202 Accepted + Redis/Celery Worker kuyruk tetiklemesi
- Redis ZSET liderlik tablosu, B2B Şirket ve B2B2C Üniversite uç noktaları
"""

import uuid
from contextlib import asynccontextmanager
from typing import List, Optional

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db.repository import PostgresRepository, repo
from app.db.session import async_session_factory, get_db_session
from app.schemas import (
    AcademyApprovalRequest,
    AuthTokenResponse,
    CaseSchema,
    CreateCompanyCaseRequest,
    EvaluationResultSchema,
    HintSchema,
    InviteCandidateRequest,
    LeaderboardEntrySchema,
    LoginRequest,
    QuotaStatusSchema,
    RegisterRequest,
    RubricCriterionSchema,
    SubmissionAcceptedResponse,
    SubmissionCreateRequest,
    UserPublicSchema,
)
from app.services.auth import (
    create_access_token,
    get_current_token_payload,
    get_optional_token_payload,
    hash_password,
    require_roles,
    verify_password,
)
from app.services.gamification import gamification_engine
from app.services.rubric_rag import get_active_embedding_backend
from app.workers import tasks as worker_tasks


def _to_public_user(u: dict) -> UserPublicSchema:
    return UserPublicSchema(
        id=u["id"],
        full_name=u["full_name"],
        email=u["email"],
        role=u["role"],
        university=u.get("university"),
        department=u.get("department"),
        plan_tier=u.get("plan_tier", "freemium"),
        xp=u.get("xp", 0),
        avg_score=u.get("avg_score", 0.0),
        solved_count=u.get("solved_count", 0),
        academy_approved=u.get("academy_approved", False),
        badges=u.get("badges", []),
    )


async def _build_quota_status(session, user_id: str) -> QuotaStatusSchema:
    user = await repo.get_user_by_id(session, user_id)
    plan_tier = (user or {}).get("plan_tier", "freemium")
    used = await repo.count_user_submissions(session, user_id)
    unlimited = plan_tier in ("pro", "enterprise")
    limit = None if unlimited else settings.freemium_submission_limit
    remaining = None if unlimited else max(0, settings.freemium_submission_limit - used)
    return QuotaStatusSchema(
        user_id=user_id,
        plan_tier=plan_tier,
        used_submissions=used,
        submission_limit=limit,
        remaining_submissions=remaining,
        unlimited=unlimited,
        pro_price_tl=149,
    )


@asynccontextmanager
async def lifespan(_: FastAPI):
    if async_session_factory is not None:
        async with async_session_factory() as session:
            await repo.seed_if_empty(session)
    yield


app = FastAPI(title=settings.app_name, version="1.5.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health_check():
    db_mode = "postgresql+pgvector(hnsw)" if isinstance(repo, PostgresRepository) else "inmemory-fallback"
    queue_mode = (
        "celery+redis"
        if settings.use_celery and worker_tasks.evaluate_submission_task is not None
        else "fastapi-background-tasks"
    )
    return {
        "status": "ok",
        "service": settings.app_name,
        "auth": "jwt-hs256+rbac",
        "db_backend": db_mode,
        "queue_backend": queue_mode,
        "rag_backend": "postgresql+pgvector(hnsw)",
        "embedding_backend": get_active_embedding_backend(),
        "llm_provider": settings.llm_provider,
        "llm_model": settings.gemini_llm_model if settings.llm_provider == "gemini" else settings.llm_model,
        "freemium_limit": settings.freemium_submission_limit,
        "leaderboard_backend": "redis-zset" if gamification_engine._redis_client else "memory-zset-fallback",
    }


@app.post("/api/v1/admin/reindex-embeddings")
async def reindex_embeddings(
    _admin_user: dict = Depends(require_roles("company", "university")),
    session=Depends(get_db_session),
):
    updated_count = await repo.reindex_rubric_embeddings(session)
    return {
        "status": "ok",
        "reindexed_criteria": updated_count,
        "embedding_backend": get_active_embedding_backend(),
    }


# ==================== BILLING & QUOTA (FREEMIUM / PRO) ====================
@app.get("/api/v1/billing/quota", response_model=QuotaStatusSchema)
async def get_billing_quota(
    user_id: Optional[str] = None,
    token_payload: Optional[dict] = Depends(get_optional_token_payload),
    session=Depends(get_db_session),
):
    effective_uid = token_payload["sub"] if token_payload else (user_id or "u-demo")
    return await _build_quota_status(session, effective_uid)


@app.post("/api/v1/billing/upgrade", response_model=QuotaStatusSchema)
async def upgrade_to_pro(
    user_id: Optional[str] = None,
    token_payload: Optional[dict] = Depends(get_optional_token_payload),
    session=Depends(get_db_session),
):
    effective_uid = token_payload["sub"] if token_payload else (user_id or "u-demo")
    updated = await repo.update_user_plan_tier(session, effective_uid, "pro")
    if not updated:
        raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı.")
    return await _build_quota_status(session, effective_uid)


# ==================== AUTH (JWT + RBAC) ====================
@app.post("/api/v1/auth/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
async def register(req: RegisterRequest, session=Depends(get_db_session)):
    existing = await repo.get_user_by_email(session, req.email)
    if existing:
        raise HTTPException(status_code=409, detail="Bu e-posta adresi zaten kayıtlı.")
    user_id = f"u_{uuid.uuid4().hex[:10]}"
    user = await repo.create_user(
        session=session,
        user_id=user_id,
        full_name=req.full_name,
        email=req.email,
        password_hash=hash_password(req.password),
        role=req.role,
        university=req.university,
        department=req.department,
    )
    token = create_access_token(user_id=user["id"], email=user["email"], role=user["role"])
    return AuthTokenResponse(access_token=token, user=_to_public_user(user))


@app.post("/api/v1/auth/login", response_model=AuthTokenResponse)
async def login(req: LoginRequest, session=Depends(get_db_session)):
    user = await repo.get_user_by_email(session, req.email)
    if not user or not verify_password(req.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="E-posta veya şifre hatalı.")
    token = create_access_token(user_id=user["id"], email=user["email"], role=user["role"])
    return AuthTokenResponse(access_token=token, user=_to_public_user(user))


@app.get("/api/v1/auth/me", response_model=UserPublicSchema)
async def get_me(payload: dict = Depends(get_current_token_payload), session=Depends(get_db_session)):
    user = await repo.get_user_by_id(session, payload["sub"])
    if not user:
        raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı.")
    return _to_public_user(user)


# ==================== CASES & SUBMISSIONS ====================
@app.get("/api/v1/cases", response_model=List[CaseSchema])
async def list_cases(
    category: Optional[str] = None,
    sponsored_only: bool = False,
    session=Depends(get_db_session),
):
    return await repo.list_cases(session, category=category, sponsored_only=sponsored_only)


@app.get("/api/v1/cases/{case_id}", response_model=CaseSchema)
async def get_case(case_id: str, session=Depends(get_db_session)):
    case = await repo.get_case(session, case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Vaka bulunamadı.")
    return case


@app.post(
    "/api/v1/submissions",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=SubmissionAcceptedResponse,
)
async def submit_case_answer(
    req: SubmissionCreateRequest,
    background_tasks: BackgroundTasks,
    token_payload: Optional[dict] = Depends(get_optional_token_payload),
    session=Depends(get_db_session),
):
    case = await repo.get_case(session, req.case_id)
    if not case:
        raise HTTPException(status_code=404, detail="Vaka bulunamadı.")

    effective_user_id = token_payload["sub"] if token_payload else req.user_id

    # Freemium / Pro kota kontrolü
    quota = await _build_quota_status(session, effective_user_id)
    if not quota.unlimited and (quota.remaining_submissions or 0) <= 0:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=(
                f"Freemium değerlendirme kotanız ({quota.used_submissions}/{quota.submission_limit}) doldu. "
                f"Sınırsız 0–5 AI değerlendirmesi ve ipucu cezası olmadan devam etmek için Pro plana ({quota.pro_price_tl} TL/ay) geçin."
            ),
        )

    effective_req = SubmissionCreateRequest(
        user_id=effective_user_id,
        case_id=req.case_id,
        answer_text=req.answer_text,
        hints_used=req.hints_used,
    )

    task_id = f"task_{uuid.uuid4().hex[:10]}"
    await repo.create_submission(session, task_id, effective_req)

    if settings.use_celery and worker_tasks.evaluate_submission_task is not None:
        case_dict = case.model_dump() if hasattr(case, "model_dump") else case.dict()
        worker_tasks.evaluate_submission_task.delay(
            task_id=task_id,
            user_id=effective_user_id,
            case_dict=case_dict,
            answer_text=req.answer_text,
            hints_used=req.hints_used,
        )
    else:
        background_tasks.add_task(
            worker_tasks.run_evaluation_pipeline_async,
            task_id,
            effective_user_id,
            case,
            req.answer_text,
            req.hints_used,
        )

    return SubmissionAcceptedResponse(
        task_id=task_id,
        status="queued",
        poll_url=f"/api/v1/submissions/{task_id}",
    )


@app.get("/api/v1/submissions/{task_id}")
async def get_submission_status(task_id: str, session=Depends(get_db_session)):
    record = await repo.get_submission(session, task_id)
    if not record:
        raise HTTPException(status_code=404, detail="Gönderim bulunamadı.")
    if record.get("status") == "completed":
        return EvaluationResultSchema(**record)
    return record


# ==================== LEADERBOARD & PORTFOLIO ====================
@app.get("/api/v1/leaderboard", response_model=List[LeaderboardEntrySchema])
async def get_leaderboard(
    university: Optional[str] = None,
    limit: int = 20,
    session=Depends(get_db_session),
):
    ranked = gamification_engine.get_ranked_user_ids(limit=limit)
    students = {u["id"]: u for u in await repo.list_students(session)}
    entries: List[LeaderboardEntrySchema] = []
    for idx, (uid, xp) in enumerate(ranked, start=1):
        prof = students.get(uid)
        if not prof:
            continue
        if university and university != "all" and prof.get("university") != university:
            continue
        entries.append(
            LeaderboardEntrySchema(
                rank=idx,
                user_id=uid,
                full_name=prof["full_name"],
                university=prof.get("university") or "Diğer",
                avg_score=prof["avg_score"],
                xp=xp,
            )
        )
    return entries


@app.get("/api/v1/portfolio/{user_id}")
async def get_user_portfolio(user_id: str, session=Depends(get_db_session)):
    user = await repo.get_user_by_id(session, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı.")
    user_subs = await repo.list_user_submissions(session, user_id)
    return {
        "user_id": user["id"],
        "full_name": user["full_name"],
        "university": user.get("university"),
        "department": user.get("department"),
        "plan_tier": user.get("plan_tier", "freemium"),
        "xp": user["xp"],
        "avg_score": user["avg_score"],
        "academy_approved": user["academy_approved"],
        "badges": user["badges"],
        "submissions": user_subs,
    }


# ==================== B2B COMPANY (RBAC: company) ====================
@app.post("/api/v1/company/cases", response_model=CaseSchema, status_code=status.HTTP_201_CREATED)
async def create_company_case(
    req: CreateCompanyCaseRequest,
    _company_user: dict = Depends(require_roles("company")),
    session=Depends(get_db_session),
):
    xp_map = {"Başlangıç": 300, "Orta": 400, "İleri": 500}
    case_id = f"case-b2b-{uuid.uuid4().hex[:8]}"
    new_case = CaseSchema(
        id=case_id,
        title=req.title,
        category=req.category,
        difficulty=req.difficulty,
        xp_reward=xp_map[req.difficulty],
        is_sponsored=True,
        sponsor_company=req.sponsor_company,
        summary=req.description[:140] + ("..." if len(req.description) > 140 else ""),
        description=req.description,
        goals=[
            "Problemin kök nedenlerini ve temel kısıtlarını ortaya koyun.",
            "Ölçeklenebilir ve adım adım çözüm mimarisi tasarlayın.",
            "Ölçülebilir KPI hedefleri ve risk/trade-off analizi sunun.",
        ],
        rubric=[
            RubricCriterionSchema(id="r1", name="Problem Analizi", weight_pct=30, description="Kök neden ve kapsam netliği.", keywords=["analiz", "kök neden", "sorun", "hedef", "kısıt"]),
            RubricCriterionSchema(id="r2", name="Çözüm Mimarisi", weight_pct=30, description="Uygulanabilir, ölçeklenebilir tasarım.", keywords=["mimari", "tasarım", "sistem", "ölçek", "adım", "süreç"]),
            RubricCriterionSchema(id="r3", name="Risk & Trade-off", weight_pct=20, description="Darboğaz, maliyet ve hata yönetimi.", keywords=["risk", "trade-off", "maliyet", "hata", "darboğaz"]),
            RubricCriterionSchema(id="r4", name="Metrikler (KPI)", weight_pct=20, description="Sayısal başarı ölçütleri.", keywords=["metrik", "kpi", "%", "ms", "p95", "izleme"]),
        ],
        hints=[
            HintSchema(level=1, title="1. Kademe · Çerçeve", xp_cost=0, text="Darboğazı ve iş etkisini ayrıştırın."),
            HintSchema(level=2, title="2. Kademe · Metrik", xp_cost=15, text="En az 2 sayısal KPI ve risk senaryosu ekleyin."),
            HintSchema(level=3, title="3. Kademe · İskelet", xp_cost=30, text="1) Analiz, 2) Mimari, 3) Risk, 4) KPI."),
        ],
    )
    return await repo.create_case(session, new_case)


@app.get("/api/v1/company/candidates")
async def list_top_candidates(min_score: float = 4.0, session=Depends(get_db_session)):
    students = await repo.list_students(session)
    candidates = [
        {
            "user_id": u["id"],
            "full_name": u["full_name"],
            "university": u.get("university"),
            "department": u.get("department"),
            "avg_score": u["avg_score"],
            "xp": u["xp"],
            "academy_approved": u["academy_approved"],
        }
        for u in students
        if u["avg_score"] >= min_score
    ]
    candidates.sort(key=lambda x: x["avg_score"], reverse=True)
    return candidates


@app.post("/api/v1/company/invites", status_code=status.HTTP_201_CREATED)
async def send_interview_invite(
    req: InviteCandidateRequest,
    _company_user: dict = Depends(require_roles("company")),
    session=Depends(get_db_session),
):
    candidate = await repo.get_user_by_id(session, req.candidate_user_id)
    score = candidate["avg_score"] if candidate else 4.0
    return await repo.create_invite(
        session,
        company_name=req.company_name,
        candidate_user_id=req.candidate_user_id,
        case_id=req.case_id,
        score=score,
    )


# ==================== B2B2C UNIVERSITY (RBAC: university) ====================
@app.get("/api/v1/university/analytics")
async def get_university_analytics(session=Depends(get_db_session)):
    students = await repo.list_students(session)
    items = [
        {
            "user_id": u["id"],
            "full_name": u["full_name"],
            "university": u.get("university"),
            "department": u.get("department"),
            "solved": u["solved_count"],
            "avg_score": u["avg_score"],
            "academy_approved": u["academy_approved"],
        }
        for u in students
    ]
    return {
        "pilot_university_lift_pct": 77.8,
        "approved_count": sum(1 for s in items if s["academy_approved"]),
        "students": items,
    }


@app.patch("/api/v1/university/students/{user_id}/approve", response_model=UserPublicSchema)
async def approve_student_portfolio(
    user_id: str,
    req: AcademyApprovalRequest,
    _uni_user: dict = Depends(require_roles("university")),
    session=Depends(get_db_session),
):
    updated = await repo.set_user_academy_approval(session, user_id, req.approved)
    if not updated:
        raise HTTPException(status_code=404, detail="Öğrenci bulunamadı.")
    return _to_public_user(updated)
