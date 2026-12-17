"""
Celery Worker Görev Tanımı:
4 adımlı olay güdümlü değerlendirme akışını (PostgreSQL + pgvector HNSW + 0-5 LLM + Redis ZSET + users/user_badges)
hem ayrı Celery worker konteynerinde hem de yerel testlerde ortak olarak çalıştırır.
"""

import asyncio

from app.db.repository import repo
from app.db.session import async_session_factory, get_worker_db_session
from app.schemas import CaseSchema
from app.services.gamification import BADGE_CATALOG, gamification_engine
from app.services.rubric_rag import evaluate_submission_pipeline
from app.workers.celery_app import celery_app


async def run_evaluation_pipeline_async(
    task_id: str,
    user_id: str,
    case: CaseSchema,
    answer_text: str,
    hints_used: int,
    isolated_worker_pool: bool = False,
) -> dict:
    """
    AsyncSession üzerinden tam değerlendirme yaşam döngüsü:
    processing -> pgvector HNSW benzerlik -> 0-5 LLM -> users/user_badges DB + Redis ZSET -> PostgreSQL kayıt.
    """
    async def _run(session) -> dict:
        try:
            await repo.set_submission_processing(session, task_id)
            pgvector_sim = await repo.search_rubric_pgvector_hnsw(session, case.id, answer_text)
            eval_data = evaluate_submission_pipeline(case, answer_text, precomputed_rag_sim=pgvector_sim)

            user = await repo.get_user_by_id(session, user_id)
            is_pro = (user or {}).get("plan_tier") == "pro"
            existing_badges = (user or {}).get("badge_codes", set())

            xp_awarded = gamification_engine.calculate_xp(
                base_xp=case.xp_reward,
                score_0_5=eval_data["overall_score"],
                hints_used=hints_used,
                is_pro=is_pro,
            )
            new_badge_codes = gamification_engine.evaluate_new_badges(
                existing_badges=existing_badges,
                score_0_5=eval_data["overall_score"],
                hints_used=hints_used,
                is_sponsored=case.is_sponsored,
                is_competition=case.is_competition,
            )
            await repo.apply_submission_gamification(
                session=session,
                user_id=user_id,
                xp_earned=xp_awarded,
                score_0_5=eval_data["overall_score"],
                new_badge_codes=new_badge_codes,
            )
            rank = gamification_engine.increment_user_xp(user_id, xp_awarded)

            result = {
                "task_id": task_id,
                "case_id": case.id,
                "user_id": user_id,
                "status": "completed",
                "model": eval_data["model"],
                "rag_backend": eval_data["rag_backend"],
                "rag_similarity": eval_data["rag_similarity"],
                "overall_score": eval_data["overall_score"],
                "tier": eval_data["tier"],
                "criteria_scores": [
                    c.model_dump() if hasattr(c, "model_dump") else c.dict()
                    for c in eval_data["criteria_scores"]
                ],
                "strengths": eval_data["strengths"],
                "gaps": eval_data["gaps"],
                "next_step_advice": eval_data["next_step_advice"],
                "xp_awarded": xp_awarded,
                "new_badges": [BADGE_CATALOG[c]["name"] for c in new_badge_codes if c in BADGE_CATALOG],
                "leaderboard_rank": rank,
                "latency_ms": eval_data["latency_ms"],
            }
            await repo.save_submission_result(session, task_id, result)
            return result
        except Exception as exc:
            failed = {
                "task_id": task_id,
                "case_id": case.id,
                "user_id": user_id,
                "status": "failed",
                "error": str(exc),
            }
            await repo.save_submission_result(session, task_id, failed)
            return failed

    if isolated_worker_pool:
        async with get_worker_db_session() as session:
            return await _run(session)
    if async_session_factory is not None:
        async with async_session_factory() as session:
            return await _run(session)
    return await _run(None)


if celery_app is not None:

    @celery_app.task(name="kariyer.evaluate_submission", bind=True, max_retries=3, default_retry_delay=5)
    def evaluate_submission_task(
        self,
        task_id: str,
        user_id: str,
        case_dict: dict,
        answer_text: str,
        hints_used: int,
    ):
        case = CaseSchema(**case_dict)
        try:
            return asyncio.run(
                run_evaluation_pipeline_async(
                    task_id=task_id,
                    user_id=user_id,
                    case=case,
                    answer_text=answer_text,
                    hints_used=hints_used,
                    isolated_worker_pool=True,
                )
            )
        except Exception as exc:
            raise self.retry(exc=exc)
else:
    evaluate_submission_task = None
