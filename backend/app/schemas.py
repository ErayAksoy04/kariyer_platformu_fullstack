from typing import List, Optional
from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=160)
    password: str = Field(..., min_length=6, max_length=128)
    role: str = Field("student", pattern="^(student|company|university)$")
    university: Optional[str] = "İTÜ"
    department: Optional[str] = "Bilgisayar Müh."


class LoginRequest(BaseModel):
    email: str
    password: str


class UserPublicSchema(BaseModel):
    id: str
    full_name: str
    email: str
    role: str
    university: Optional[str] = None
    department: Optional[str] = None
    plan_tier: str = "freemium"
    xp: int = 0
    avg_score: float = 0.0
    solved_count: int = 0
    academy_approved: bool = False
    badges: List[dict] = Field(default_factory=list)


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserPublicSchema


class QuotaStatusSchema(BaseModel):
    user_id: str
    plan_tier: str
    used_submissions: int
    submission_limit: Optional[int] = None
    remaining_submissions: Optional[int] = None
    unlimited: bool = False
    pro_price_tl: int = 149


class AcademyApprovalRequest(BaseModel):
    approved: bool = True


class RubricCriterionSchema(BaseModel):
    id: str
    name: str
    weight_pct: int = Field(..., ge=1, le=100)
    description: str
    keywords: List[str] = Field(default_factory=list)


class HintSchema(BaseModel):
    level: int = Field(..., ge=1, le=3)
    title: str
    xp_cost: int = 0
    text: str


class CaseSchema(BaseModel):
    id: str
    title: str
    category: str
    difficulty: str
    xp_reward: int
    is_sponsored: bool = False
    sponsor_company: Optional[str] = None
    is_competition: bool = False
    summary: str
    description: str
    goals: List[str]
    rubric: List[RubricCriterionSchema]
    hints: List[HintSchema]


class CreateCompanyCaseRequest(BaseModel):
    title: str = Field(..., min_length=5, max_length=200)
    sponsor_company: str = Field(..., min_length=2, max_length=120)
    category: str
    difficulty: str = Field(..., pattern="^(Başlangıç|Orta|İleri)$")
    description: str = Field(..., min_length=20)


class SubmissionCreateRequest(BaseModel):
    user_id: str = "u-demo"
    case_id: str
    answer_text: str = Field(..., min_length=15)
    hints_used: int = Field(0, ge=0, le=3)


class SubmissionAcceptedResponse(BaseModel):
    task_id: str
    status: str = "queued"
    message: str = "Gönderim Redis/Celery kuyruğuna alındı."
    poll_url: str


class CriterionScoreSchema(BaseModel):
    criterion_id: str
    name: str
    weight_pct: int
    score: float = Field(..., ge=0.0, le=5.0)
    matched_concepts: List[str]
    missing_concepts: List[str]


class EvaluationResultSchema(BaseModel):
    task_id: str
    case_id: str
    user_id: str
    status: str
    model: str
    rag_backend: str
    rag_similarity: float
    overall_score: float = Field(..., ge=0.0, le=5.0)
    tier: str
    criteria_scores: List[CriterionScoreSchema]
    strengths: List[str]
    gaps: List[str]
    next_step_advice: str
    xp_awarded: int
    new_badges: List[str]
    leaderboard_rank: int
    latency_ms: int


class LeaderboardEntrySchema(BaseModel):
    rank: int
    user_id: str
    full_name: str
    university: str
    avg_score: float
    xp: int


class InviteCandidateRequest(BaseModel):
    company_name: str
    candidate_user_id: str
    case_id: str
