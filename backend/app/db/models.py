"""SQLAlchemy 2.0 Async + pgvector ORM modelleri (Kullanıcı, Rozet, Vaka, Rubrik, Gönderim, Davet)."""

try:
    from pgvector.sqlalchemy import Vector
    from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, func
    from sqlalchemy.dialects.postgresql import JSONB
    from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

    class Base(DeclarativeBase):
        pass

    class UserModel(Base):
        __tablename__ = "users"

        id: Mapped[str] = mapped_column(String(64), primary_key=True)
        full_name: Mapped[str] = mapped_column(String(120), nullable=False)
        email: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
        password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
        role: Mapped[str] = mapped_column(String(24), default="student")
        university: Mapped[str | None] = mapped_column(String(120), nullable=True)
        department: Mapped[str | None] = mapped_column(String(120), nullable=True)
        plan_tier: Mapped[str] = mapped_column(String(20), default="freemium")
        xp: Mapped[int] = mapped_column(Integer, default=0)
        avg_score: Mapped[float] = mapped_column(Numeric(3, 1), default=0.0)
        solved_count: Mapped[int] = mapped_column(Integer, default=0)
        streak_days: Mapped[int] = mapped_column(Integer, default=0)
        academy_approved: Mapped[bool] = mapped_column(Boolean, default=False)
        created_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now())

    class UserBadgeModel(Base):
        __tablename__ = "user_badges"
        __table_args__ = (UniqueConstraint("user_id", "badge_code", name="uq_user_badge"),)

        id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
        user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id", ondelete="CASCADE"))
        badge_code: Mapped[str] = mapped_column(String(48), nullable=False)
        unlocked_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now())

    class CaseModel(Base):
        __tablename__ = "cases"

        id: Mapped[str] = mapped_column(String(64), primary_key=True)
        title: Mapped[str] = mapped_column(String(200), nullable=False)
        category: Mapped[str] = mapped_column(String(80), nullable=False)
        difficulty: Mapped[str] = mapped_column(String(24), nullable=False)
        xp_reward: Mapped[int] = mapped_column(Integer, default=300)
        is_sponsored: Mapped[bool] = mapped_column(Boolean, default=False)
        sponsor_company: Mapped[str | None] = mapped_column(String(120), nullable=True)
        is_competition: Mapped[bool] = mapped_column(Boolean, default=False)
        summary: Mapped[str] = mapped_column(Text, nullable=False)
        description: Mapped[str] = mapped_column(Text, nullable=False)
        goals: Mapped[list] = mapped_column(JSONB, default=list)
        hints: Mapped[list] = mapped_column(JSONB, default=list)

    class RubricCriterionModel(Base):
        __tablename__ = "rubric_criteria"

        id: Mapped[str] = mapped_column(String(64), primary_key=True)
        case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.id", ondelete="CASCADE"))
        name: Mapped[str] = mapped_column(String(140), nullable=False)
        weight_pct: Mapped[int] = mapped_column(Integer, nullable=False)
        description: Mapped[str] = mapped_column(Text, nullable=False)
        keywords: Mapped[list] = mapped_column(JSONB, default=list)
        embedding: Mapped[list[float] | None] = mapped_column(Vector(384), nullable=True)

    class SubmissionModel(Base):
        __tablename__ = "submissions"

        task_id: Mapped[str] = mapped_column(String(64), primary_key=True)
        user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id", ondelete="CASCADE"))
        case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.id", ondelete="CASCADE"))
        answer_text: Mapped[str] = mapped_column(Text, nullable=False)
        hints_used: Mapped[int] = mapped_column(Integer, default=0)
        status: Mapped[str] = mapped_column(String(24), default="queued")
        overall_score: Mapped[float | None] = mapped_column(Numeric(3, 1), nullable=True)
        rubric_result: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
        xp_awarded: Mapped[int] = mapped_column(Integer, default=0)
        latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
        created_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now())

    class InterviewInviteModel(Base):
        __tablename__ = "interview_invites"

        id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
        company_name: Mapped[str] = mapped_column(String(120), nullable=False)
        candidate_user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id", ondelete="CASCADE"))
        case_id: Mapped[str] = mapped_column(String(64), ForeignKey("cases.id", ondelete="CASCADE"))
        rubric_score: Mapped[float] = mapped_column(Numeric(3, 1), nullable=False)
        status: Mapped[str] = mapped_column(String(24), default="sent")
        created_at: Mapped[str] = mapped_column(DateTime(timezone=True), server_default=func.now())

    SQLALCHEMY_AVAILABLE = True

except ImportError:
    Base = None
    UserModel = None
    UserBadgeModel = None
    CaseModel = None
    RubricCriterionModel = None
    SubmissionModel = None
    InterviewInviteModel = None
    SQLALCHEMY_AVAILABLE = False
