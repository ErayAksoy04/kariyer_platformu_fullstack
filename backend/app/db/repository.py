"""
Veri Erişim Katmanı (Repository Pattern):
- PostgresRepository: AsyncSession üzerinden gerçek PostgreSQL + pgvector (HNSW <=>) sorguları
  (users, user_badges, cases, rubric_criteria, submissions, interview_invites)
- InMemoryRepository: SQLAlchemy/PostgreSQL olmayan yerel test ortamları için birebir aynı async arayüz
"""

from typing import Dict, List, Optional, Set

from app.config import settings
from app.db.models import (
    CaseModel,
    InterviewInviteModel,
    RubricCriterionModel,
    SQLALCHEMY_AVAILABLE,
    SubmissionModel,
    UserBadgeModel,
    UserModel,
)
from app.schemas import CaseSchema, HintSchema, RubricCriterionSchema, SubmissionCreateRequest
from app.seed import get_seed_cases
from app.services.auth import hash_password
from app.services.gamification import BADGE_CATALOG, gamification_engine
from app.services.rubric_rag import compute_text_embedding, format_rag_similarity

if SQLALCHEMY_AVAILABLE:
    from sqlalchemy import func, select, text


def _criterion_embedding_list(crit: RubricCriterionSchema) -> list[float]:
    ref_text = f"{crit.name} {crit.description} {' '.join(crit.keywords)}"
    return compute_text_embedding(
        ref_text, settings.embedding_dim, task_type="RETRIEVAL_DOCUMENT"
    ).tolist()


def _seed_users_data() -> list[dict]:
    demo_pw = hash_password("demo1234")
    return [
        {"id": "u1", "full_name": "Zeynep Kaya", "email": "zeynep@itu.edu.tr", "password_hash": demo_pw, "role": "student", "university": "İTÜ", "department": "Bilgisayar Müh.", "plan_tier": "pro", "xp": 1920, "avg_score": 4.7, "solved_count": 5, "academy_approved": True, "badges": ["FIRST_CASE", "RUBRIC_MASTER", "SPONSOR_CANDIDATE"]},
        {"id": "u2", "full_name": "Mert Demir", "email": "mert@odtu.edu.tr", "password_hash": demo_pw, "role": "student", "university": "ODTÜ", "department": "Endüstri Müh.", "plan_tier": "freemium", "xp": 1740, "avg_score": 4.5, "solved_count": 4, "academy_approved": True, "badges": ["FIRST_CASE", "RUBRIC_MASTER"]},
        {"id": "u3", "full_name": "Selin Arslan", "email": "selin@boun.edu.tr", "password_hash": demo_pw, "role": "student", "university": "Boğaziçi", "department": "Yönetim Bilişim", "plan_tier": "pro", "xp": 1580, "avg_score": 4.4, "solved_count": 4, "academy_approved": True, "badges": ["FIRST_CASE", "SPONSOR_CANDIDATE"]},
        {"id": "u-demo", "full_name": "Demo Öğrenci", "email": "ogrenci@itu.edu.tr", "password_hash": demo_pw, "role": "student", "university": "İTÜ", "department": "Bilgisayar Müh.", "plan_tier": "freemium", "xp": 1250, "avg_score": 4.2, "solved_count": 1, "academy_approved": True, "badges": ["FIRST_CASE"]},
        {"id": "u4", "full_name": "Caner Yılmaz", "email": "caner@yildiz.edu.tr", "password_hash": demo_pw, "role": "student", "university": "YTÜ", "department": "Bilgisayar Müh.", "plan_tier": "freemium", "xp": 1120, "avg_score": 4.0, "solved_count": 3, "academy_approved": False, "badges": ["FIRST_CASE"]},
        {"id": "comp-paycore", "full_name": "PayCore İK Yöneticisi", "email": "ik@paycore.com", "password_hash": demo_pw, "role": "company", "university": None, "department": "PayCore Finans", "plan_tier": "enterprise", "xp": 0, "avg_score": 0.0, "solved_count": 0, "academy_approved": False, "badges": []},
        {"id": "uni-itu", "full_name": "İTÜ Kariyer Merkezi", "email": "kariyer@itu.edu.tr", "password_hash": demo_pw, "role": "university", "university": "İTÜ", "department": "Kariyer Merkezi", "plan_tier": "enterprise", "xp": 0, "avg_score": 0.0, "solved_count": 0, "academy_approved": False, "badges": []},
    ]


class PostgresRepository:
    """PostgreSQL 16 + pgvector (HNSW) üzerinde AsyncSession ile çalışan ana repository."""

    async def seed_if_empty(self, session) -> None:
        # 1. Seed Users + Badges + Redis ZSET sync
        existing_user = (await session.execute(select(UserModel.id).limit(1))).first()
        if existing_user is None:
            seed_users = _seed_users_data()
            for u in seed_users:
                session.add(
                    UserModel(
                        id=u["id"],
                        full_name=u["full_name"],
                        email=u["email"],
                        password_hash=u["password_hash"],
                        role=u["role"],
                        university=u["university"],
                        department=u["department"],
                        plan_tier=u["plan_tier"],
                        xp=u["xp"],
                        avg_score=u["avg_score"],
                        solved_count=u["solved_count"],
                        academy_approved=u["academy_approved"],
                    )
                )
            await session.commit()
            for u in seed_users:
                for b_code in u["badges"]:
                    session.add(UserBadgeModel(user_id=u["id"], badge_code=b_code))
                if u["role"] == "student":
                    gamification_engine.sync_user_xp(u["id"], u["xp"])
            await session.commit()
        else:
            students = (await session.execute(select(UserModel).where(UserModel.role == "student"))).scalars().all()
            for st in students:
                gamification_engine.sync_user_xp(st.id, st.xp)

        # 2. Seed Cases + pgvector Rubric Embeddings
        existing_case = (await session.execute(select(CaseModel.id).limit(1))).first()
        if existing_case is None:
            for case in get_seed_cases():
                await self.create_case(session, case)

    # ---------- USERS & BADGES ----------
    async def _user_row_to_dict(self, session, row: UserModel) -> dict:
        badge_rows = (
            await session.execute(select(UserBadgeModel.badge_code).where(UserBadgeModel.user_id == row.id))
        ).scalars().all()
        return {
            "id": row.id,
            "full_name": row.full_name,
            "email": row.email,
            "password_hash": row.password_hash,
            "role": row.role,
            "university": row.university,
            "department": row.department,
            "plan_tier": row.plan_tier,
            "xp": row.xp,
            "avg_score": float(row.avg_score or 0.0),
            "solved_count": row.solved_count,
            "academy_approved": row.academy_approved,
            "badge_codes": set(badge_rows),
            "badges": [BADGE_CATALOG[c] for c in badge_rows if c in BADGE_CATALOG],
        }

    async def get_user_by_email(self, session, email: str) -> Optional[dict]:
        row = (await session.execute(select(UserModel).where(UserModel.email == email.lower()))).scalar_one_or_none()
        return await self._user_row_to_dict(session, row) if row else None

    async def get_user_by_id(self, session, user_id: str) -> Optional[dict]:
        row = await session.get(UserModel, user_id)
        return await self._user_row_to_dict(session, row) if row else None

    async def create_user(
        self,
        session,
        user_id: str,
        full_name: str,
        email: str,
        password_hash: str,
        role: str,
        university: Optional[str],
        department: Optional[str],
    ) -> dict:
        row = UserModel(
            id=user_id,
            full_name=full_name,
            email=email.lower(),
            password_hash=password_hash,
            role=role,
            university=university,
            department=department,
            plan_tier="freemium",
            xp=0,
            avg_score=0.0,
            solved_count=0,
            academy_approved=False,
        )
        session.add(row)
        await session.commit()
        if role == "student":
            gamification_engine.sync_user_xp(user_id, 0)
        return await self._user_row_to_dict(session, row)

    async def list_students(self, session) -> List[dict]:
        rows = (await session.execute(select(UserModel).where(UserModel.role == "student"))).scalars().all()
        return [await self._user_row_to_dict(session, r) for r in rows]

    async def apply_submission_gamification(
        self,
        session,
        user_id: str,
        xp_earned: int,
        score_0_5: float,
        new_badge_codes: List[str],
    ) -> None:
        row = await session.get(UserModel, user_id)
        if not row:
            return
        prev_solved = row.solved_count
        row.solved_count = prev_solved + 1
        row.avg_score = round(((float(row.avg_score or 0.0) * prev_solved) + score_0_5) / row.solved_count, 1)
        row.xp += xp_earned
        for code in new_badge_codes:
            session.add(UserBadgeModel(user_id=user_id, badge_code=code))
        await session.commit()

    async def set_user_academy_approval(self, session, user_id: str, approved: bool) -> Optional[dict]:
        row = await session.get(UserModel, user_id)
        if not row:
            return None
        row.academy_approved = approved
        await session.commit()
        return await self._user_row_to_dict(session, row)

    async def update_user_plan_tier(self, session, user_id: str, plan_tier: str) -> Optional[dict]:
        row = await session.get(UserModel, user_id)
        if not row:
            return None
        row.plan_tier = plan_tier
        await session.commit()
        return await self._user_row_to_dict(session, row)

    # ---------- CASES & PGVECTOR HNSW ----------
    async def _hydrate_case(self, session, row: CaseModel) -> CaseSchema:
        crit_rows = (
            await session.execute(select(RubricCriterionModel).where(RubricCriterionModel.case_id == row.id))
        ).scalars().all()
        return CaseSchema(
            id=row.id,
            title=row.title,
            category=row.category,
            difficulty=row.difficulty,
            xp_reward=row.xp_reward,
            is_sponsored=row.is_sponsored,
            sponsor_company=row.sponsor_company,
            is_competition=row.is_competition,
            summary=row.summary,
            description=row.description,
            goals=row.goals or [],
            rubric=[
                RubricCriterionSchema(
                    id=c.id.replace(f"{row.id}_", ""),
                    name=c.name,
                    weight_pct=c.weight_pct,
                    description=c.description,
                    keywords=c.keywords or [],
                )
                for c in crit_rows
            ],
            hints=[HintSchema(**h) for h in (row.hints or [])],
        )

    async def list_cases(
        self, session, category: Optional[str] = None, sponsored_only: bool = False
    ) -> List[CaseSchema]:
        stmt = select(CaseModel)
        if category and category != "all":
            stmt = stmt.where(CaseModel.category == category)
        if sponsored_only:
            stmt = stmt.where(CaseModel.is_sponsored.is_(True))
        rows = (await session.execute(stmt)).scalars().all()
        return [await self._hydrate_case(session, r) for r in rows]

    async def get_case(self, session, case_id: str) -> Optional[CaseSchema]:
        row = await session.get(CaseModel, case_id)
        return await self._hydrate_case(session, row) if row else None

    async def create_case(self, session, case: CaseSchema) -> CaseSchema:
        hints_json = [h.model_dump() if hasattr(h, "model_dump") else h.dict() for h in case.hints]
        session.add(
            CaseModel(
                id=case.id,
                title=case.title,
                category=case.category,
                difficulty=case.difficulty,
                xp_reward=case.xp_reward,
                is_sponsored=case.is_sponsored,
                sponsor_company=case.sponsor_company,
                is_competition=case.is_competition,
                summary=case.summary,
                description=case.description,
                goals=case.goals,
                hints=hints_json,
            )
        )
        await session.flush()
        for crit in case.rubric:
            session.add(
                RubricCriterionModel(
                    id=f"{case.id}_{crit.id}",
                    case_id=case.id,
                    name=crit.name,
                    weight_pct=crit.weight_pct,
                    description=crit.description,
                    keywords=crit.keywords,
                    embedding=_criterion_embedding_list(crit),
                )
            )
        await session.commit()
        return case

    async def reindex_rubric_embeddings(self, session) -> int:
        """Mevcut tüm rubrik kriterlerinin pgvector embedding'lerini aktif modelle yeniden üretir."""
        rows = (await session.execute(select(RubricCriterionModel))).scalars().all()
        for row in rows:
            ref_text = f"{row.name} {row.description} {' '.join(row.keywords or [])}"
            row.embedding = compute_text_embedding(
                ref_text, settings.embedding_dim, task_type="RETRIEVAL_DOCUMENT"
            ).tolist()
        await session.commit()
        return len(rows)

    async def search_rubric_pgvector_hnsw(
        self, session, case_id: str, answer_text: str, top_k: int = 4
    ) -> float:
        q_vec = compute_text_embedding(
            answer_text, settings.embedding_dim, task_type="RETRIEVAL_QUERY"
        ).tolist()
        vec_literal = "[" + ",".join(f"{x:.6f}" for x in q_vec) + "]"
        sql = text(
            """
            SELECT 1 - (embedding <=> CAST(:qvec AS vector)) AS similarity
            FROM rubric_criteria
            WHERE case_id = :case_id AND embedding IS NOT NULL
            ORDER BY embedding <=> CAST(:qvec AS vector)
            LIMIT :top_k
            """
        )
        rows = (await session.execute(sql, {"qvec": vec_literal, "case_id": case_id, "top_k": top_k})).fetchall()
        if not rows:
            return 0.65
        avg_sim = sum(float(r[0]) for r in rows) / len(rows)
        return format_rag_similarity(avg_sim)

    # ---------- SUBMISSIONS & INVITES ----------
    async def count_user_submissions(self, session, user_id: str) -> int:
        stmt = select(func.count(SubmissionModel.task_id)).where(
            SubmissionModel.user_id == user_id,
            SubmissionModel.status != "failed",
        )
        return int((await session.execute(stmt)).scalar() or 0)

    async def create_submission(self, session, task_id: str, req: SubmissionCreateRequest) -> dict:
        session.add(
            SubmissionModel(
                task_id=task_id,
                user_id=req.user_id,
                case_id=req.case_id,
                answer_text=req.answer_text,
                hints_used=req.hints_used,
                status="queued",
            )
        )
        await session.commit()
        return {"task_id": task_id, "case_id": req.case_id, "user_id": req.user_id, "status": "queued"}

    async def set_submission_processing(self, session, task_id: str) -> None:
        row = await session.get(SubmissionModel, task_id)
        if row:
            row.status = "processing"
            await session.commit()

    async def save_submission_result(self, session, task_id: str, result: dict) -> None:
        row = await session.get(SubmissionModel, task_id)
        if not row:
            return
        row.status = result.get("status", "completed")
        row.overall_score = result.get("overall_score")
        row.rubric_result = result
        row.xp_awarded = result.get("xp_awarded", 0)
        row.latency_ms = result.get("latency_ms")
        await session.commit()

    async def get_submission(self, session, task_id: str) -> Optional[dict]:
        row = await session.get(SubmissionModel, task_id)
        if not row:
            return None
        if row.status == "completed" and row.rubric_result:
            return row.rubric_result
        return {
            "task_id": row.task_id,
            "case_id": row.case_id,
            "user_id": row.user_id,
            "status": row.status,
            "error": (row.rubric_result or {}).get("error") if row.status == "failed" else None,
        }

    async def list_user_submissions(self, session, user_id: str) -> List[dict]:
        stmt = select(SubmissionModel).where(
            SubmissionModel.user_id == user_id,
            SubmissionModel.status == "completed",
        )
        rows = (await session.execute(stmt)).scalars().all()
        return [r.rubric_result for r in rows if r.rubric_result]

    async def create_invite(self, session, company_name: str, candidate_user_id: str, case_id: str, score: float) -> dict:
        session.add(
            InterviewInviteModel(
                company_name=company_name,
                candidate_user_id=candidate_user_id,
                case_id=case_id,
                rubric_score=score,
                status="sent",
            )
        )
        await session.commit()
        return {
            "company_name": company_name,
            "candidate_user_id": candidate_user_id,
            "case_id": case_id,
            "rubric_score": score,
            "status": "sent",
        }


class InMemoryRepository:
    """Yerel testler ve PostgreSQL'siz hızlı çalıştırma için birebir aynı async arayüz."""

    def __init__(self) -> None:
        self.cases: Dict[str, CaseSchema] = {c.id: c for c in get_seed_cases()}
        self.users: Dict[str, dict] = {}
        self.user_badges: Dict[str, Set[str]] = {}
        for u in _seed_users_data():
            b_codes = set(u.pop("badges"))
            self.users[u["id"]] = u
            self.user_badges[u["id"]] = b_codes
            if u["role"] == "student":
                gamification_engine.sync_user_xp(u["id"], u["xp"])
        self.submissions: Dict[str, dict] = {}
        self.invites: List[dict] = []

    def _hydrate_user(self, u: dict) -> dict:
        codes = self.user_badges.get(u["id"], set())
        return {**u, "badge_codes": set(codes), "badges": [BADGE_CATALOG[c] for c in codes if c in BADGE_CATALOG]}

    async def seed_if_empty(self, session) -> None:
        return

    async def get_user_by_email(self, session, email: str) -> Optional[dict]:
        target = email.lower()
        for u in self.users.values():
            if u["email"].lower() == target:
                return self._hydrate_user(u)
        return None

    async def get_user_by_id(self, session, user_id: str) -> Optional[dict]:
        u = self.users.get(user_id)
        return self._hydrate_user(u) if u else None

    async def create_user(
        self, session, user_id: str, full_name: str, email: str, password_hash: str,
        role: str, university: Optional[str], department: Optional[str],
    ) -> dict:
        u = {
            "id": user_id,
            "full_name": full_name,
            "email": email.lower(),
            "password_hash": password_hash,
            "role": role,
            "university": university,
            "department": department,
            "plan_tier": "freemium",
            "xp": 0,
            "avg_score": 0.0,
            "solved_count": 0,
            "academy_approved": False,
        }
        self.users[user_id] = u
        self.user_badges[user_id] = set()
        if role == "student":
            gamification_engine.sync_user_xp(user_id, 0)
        return self._hydrate_user(u)

    async def list_students(self, session) -> List[dict]:
        return [self._hydrate_user(u) for u in self.users.values() if u["role"] == "student"]

    async def apply_submission_gamification(
        self, session, user_id: str, xp_earned: int, score_0_5: float, new_badge_codes: List[str]
    ) -> None:
        u = self.users.get(user_id)
        if not u:
            return
        prev = u["solved_count"]
        u["solved_count"] = prev + 1
        u["avg_score"] = round(((u["avg_score"] * prev) + score_0_5) / u["solved_count"], 1)
        u["xp"] += xp_earned
        self.user_badges.setdefault(user_id, set()).update(new_badge_codes)

    async def set_user_academy_approval(self, session, user_id: str, approved: bool) -> Optional[dict]:
        u = self.users.get(user_id)
        if not u:
            return None
        u["academy_approved"] = approved
        return self._hydrate_user(u)

    async def update_user_plan_tier(self, session, user_id: str, plan_tier: str) -> Optional[dict]:
        u = self.users.get(user_id)
        if not u:
            return None
        u["plan_tier"] = plan_tier
        return self._hydrate_user(u)

    async def list_cases(self, session, category: Optional[str] = None, sponsored_only: bool = False) -> List[CaseSchema]:
        items = list(self.cases.values())
        if category and category != "all":
            items = [c for c in items if c.category == category]
        if sponsored_only:
            items = [c for c in items if c.is_sponsored]
        return items

    async def get_case(self, session, case_id: str) -> Optional[CaseSchema]:
        return self.cases.get(case_id)

    async def create_case(self, session, case: CaseSchema) -> CaseSchema:
        self.cases[case.id] = case
        return case

    async def reindex_rubric_embeddings(self, session) -> int:
        return sum(len(c.rubric) for c in self.cases.values())

    async def search_rubric_pgvector_hnsw(self, session, case_id: str, answer_text: str, top_k: int = 4) -> Optional[float]:
        return None

    async def count_user_submissions(self, session, user_id: str) -> int:
        return sum(
            1
            for s in self.submissions.values()
            if s.get("user_id") == user_id and s.get("status") != "failed"
        )

    async def create_submission(self, session, task_id: str, req: SubmissionCreateRequest) -> dict:
        rec = {"task_id": task_id, "case_id": req.case_id, "user_id": req.user_id, "status": "queued"}
        self.submissions[task_id] = rec
        return rec

    async def set_submission_processing(self, session, task_id: str) -> None:
        if task_id in self.submissions:
            self.submissions[task_id]["status"] = "processing"

    async def save_submission_result(self, session, task_id: str, result: dict) -> None:
        self.submissions[task_id] = result

    async def get_submission(self, session, task_id: str) -> Optional[dict]:
        return self.submissions.get(task_id)

    async def list_user_submissions(self, session, user_id: str) -> List[dict]:
        return [s for s in self.submissions.values() if s.get("user_id") == user_id and s.get("status") == "completed"]

    async def create_invite(self, session, company_name: str, candidate_user_id: str, case_id: str, score: float) -> dict:
        rec = {"company_name": company_name, "candidate_user_id": candidate_user_id, "case_id": case_id, "rubric_score": score, "status": "sent"}
        self.invites.append(rec)
        return rec


def build_repository():
    if SQLALCHEMY_AVAILABLE and not settings.use_inmemory_fallback:
        return PostgresRepository()
    return InMemoryRepository()


repo = build_repository()
