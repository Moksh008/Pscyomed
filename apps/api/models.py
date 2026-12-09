"""ORM models. Adaptation text is never overwritten: edits create new Candidate rows (PRD §23)."""
import datetime as dt

from sqlalchemy import (JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text,
                        UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from apps.api.database import Base


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class UTCDateTime(TypeDecorator):
    """Timezone-aware UTC datetimes on every backend (SQLite otherwise returns naive values)."""
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=dt.timezone.utc)
        return value

    def process_result_value(self, value, dialect):
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=dt.timezone.utc)
        return value


class Role:
    ADMIN = "ADMIN"
    RESEARCHER = "RESEARCHER"
    CLINICIAN = "CLINICIAN"
    LINGUIST = "LINGUIST"
    AI_RESEARCHER = "AI_RESEARCHER"
    ALL = [ADMIN, RESEARCHER, CLINICIAN, LINGUIST, AI_RESEARCHER]
    REVIEWERS = [ADMIN, RESEARCHER, CLINICIAN, LINGUIST]


class CandidateStatus:
    GENERATED = "GENERATED"
    APPROVED = "APPROVED"
    REVISION_REQUESTED = "REVISION_REQUESTED"
    REJECTED = "REJECTED"
    SUPERSEDED = "SUPERSEDED"


class Decision:
    ACCEPT = "ACCEPT"
    REVISE = "REVISE"
    REJECT = "REJECT"
    ALL = [ACCEPT, REVISE, REJECT]
    TO_STATUS = {ACCEPT: CandidateStatus.APPROVED, REVISE: CandidateStatus.REVISION_REQUESTED,
                 REJECT: CandidateStatus.REJECTED}


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(255))
    hashed_password: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(32), default=Role.RESEARCHER)
    organization: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_language: Mapped[str] = mapped_column(String(64), default="English")
    target_language: Mapped[str] = mapped_column(String(64), default="Hindi")
    target_population: Mapped[str] = mapped_column(String(255), default="Indian university students")
    region: Mapped[str] = mapped_column(String(128), default="India")
    construct: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="DRAFT")
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)

    owner: Mapped[User] = relationship()
    members: Mapped[list["ProjectMember"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    instruments: Mapped[list["Instrument"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    datasets: Mapped[list["PilotDataset"]] = relationship(back_populates="project", cascade="all, delete-orphan")


class ProjectMember(Base):
    __tablename__ = "project_members"
    __table_args__ = (UniqueConstraint("project_id", "user_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    project: Mapped[Project] = relationship(back_populates="members")
    user: Mapped[User] = relationship()


class Instrument(Base):
    __tablename__ = "instruments"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(255))
    version: Mapped[str] = mapped_column(String(32), default="1.0")
    source: Mapped[str | None] = mapped_column(String(255), nullable=True)
    license: Mapped[str | None] = mapped_column(String(255), nullable=True)
    construct: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_language: Mapped[str] = mapped_column(String(64), default="English")
    original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    response_options: Mapped[list | None] = mapped_column(JSON, nullable=True)
    translated_response_options: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)

    project: Mapped[Project] = relationship(back_populates="instruments")
    items: Mapped[list["Item"]] = relationship(back_populates="instrument", cascade="all, delete-orphan",
                                               order_by="Item.item_number")


class Item(Base):
    __tablename__ = "items"
    id: Mapped[int] = mapped_column(primary_key=True)
    instrument_id: Mapped[int] = mapped_column(ForeignKey("instruments.id", ondelete="CASCADE"))
    item_number: Mapped[int] = mapped_column(Integer)
    original_text: Mapped[str] = mapped_column(Text)
    construct: Mapped[str | None] = mapped_column(String(255), nullable=True)
    response_type: Mapped[str] = mapped_column(String(32), default="Likert")
    response_options: Mapped[list | None] = mapped_column(JSON, nullable=True)

    instrument: Mapped[Instrument] = relationship(back_populates="items")
    runs: Mapped[list["AdaptationRun"]] = relationship(back_populates="item", cascade="all, delete-orphan")
    candidates: Mapped[list["Candidate"]] = relationship(back_populates="item", cascade="all, delete-orphan",
                                                         order_by="Candidate.version")


class AdaptationRun(Base):
    """One execution of the agent pipeline for an item: the research audit record (PRD §36)."""
    __tablename__ = "adaptation_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"))
    provider: Mapped[str] = mapped_column(String(64))
    model_version: Mapped[str] = mapped_column(String(128))
    target_language: Mapped[str] = mapped_column(String(64))
    target_population: Mapped[str] = mapped_column(String(255))
    prompt: Mapped[str] = mapped_column(Text)
    evidence: Mapped[list] = mapped_column(JSON, default=list)
    reward_weights: Mapped[dict] = mapped_column(JSON, default=dict)
    critic_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    translator: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)

    item: Mapped[Item] = relationship(back_populates="runs")


class Candidate(Base):
    __tablename__ = "candidates"
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), index=True)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("adaptation_runs.id", ondelete="SET NULL"), nullable=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("candidates.id", ondelete="SET NULL"), nullable=True)
    version: Mapped[int] = mapped_column(Integer)
    origin: Mapped[str] = mapped_column(String(16), default="AI")  # AI | MT (literal baseline) | EXPERT
    adapted_text: Mapped[str] = mapped_column(Text)
    back_translation: Mapped[str] = mapped_column(Text, default="")
    independent_back_translation: Mapped[str | None] = mapped_column(Text, nullable=True)
    cultural_rationale: Mapped[str] = mapped_column(Text, default="")
    risks: Mapped[list] = mapped_column(JSON, default=list)
    evidence_ids: Mapped[list] = mapped_column(JSON, default=list)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    critic_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    score_semantic: Mapped[float] = mapped_column(Float, default=0.0)
    score_cultural: Mapped[float] = mapped_column(Float, default=0.0)
    score_linguistic: Mapped[float] = mapped_column(Float, default=0.0)
    score_psychometric: Mapped[float] = mapped_column(Float, default=0.0)
    penalty_risk: Mapped[float] = mapped_column(Float, default=0.0)
    total_reward: Mapped[float] = mapped_column(Float, default=0.0)
    score_details: Mapped[dict] = mapped_column(JSON, default=dict)
    rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default=CandidateStatus.GENERATED)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)

    item: Mapped[Item] = relationship(back_populates="candidates")
    run: Mapped[AdaptationRun | None] = relationship()
    reviews: Mapped[list["ExpertReview"]] = relationship(back_populates="candidate", cascade="all, delete-orphan",
                                                         order_by="ExpertReview.created_at")


class ExpertReview(Base):
    __tablename__ = "expert_reviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    candidate_id: Mapped[int] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"), index=True)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    semantic_rating: Mapped[int] = mapped_column(Integer)
    cultural_rating: Mapped[int] = mapped_column(Integer)
    linguistic_rating: Mapped[int] = mapped_column(Integer)
    psychometric_rating: Mapped[int] = mapped_column(Integer)
    overall_rating: Mapped[int] = mapped_column(Integer)
    decision: Mapped[str] = mapped_column(String(16))
    flags: Mapped[list] = mapped_column(JSON, default=list)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)

    candidate: Mapped[Candidate] = relationship(back_populates="reviews")
    reviewer: Mapped[User] = relationship()


class PilotDataset(Base):
    __tablename__ = "pilot_datasets"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(255))
    columns: Mapped[list] = mapped_column(JSON)
    data: Mapped[list] = mapped_column(JSON)  # pseudonymized numeric matrix only
    dropped_columns: Mapped[list] = mapped_column(JSON, default=list)
    uploaded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)

    project: Mapped[Project] = relationship(back_populates="datasets")
    reports: Mapped[list["PsychometricReport"]] = relationship(back_populates="dataset", cascade="all, delete-orphan")


class PsychometricReport(Base):
    __tablename__ = "psychometric_reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("pilot_datasets.id", ondelete="CASCADE"))
    results: Mapped[dict] = mapped_column(JSON)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)

    dataset: Mapped[PilotDataset] = relationship(back_populates="reports")


class KnowledgeDocument(Base):
    """User-contributed evidence for the cultural knowledge base (in addition to the bundled corpus)."""
    __tablename__ = "knowledge_documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(500))
    content: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(500))
    source_type: Mapped[str] = mapped_column(String(64), default="research_paper")
    language: Mapped[str] = mapped_column(String(64), default="Hindi")
    region: Mapped[str | None] = mapped_column(String(128), nullable=True)
    population: Mapped[str | None] = mapped_column(String(255), nullable=True)
    domain: Mapped[str | None] = mapped_column(String(128), nullable=True)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    keywords: Mapped[list] = mapped_column(JSON, default=list)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    project_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    entity_type: Mapped[str] = mapped_column(String(64))
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    action: Mapped[str] = mapped_column(String(64))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)


class JobStatus:
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    ACTIVE = [QUEUED, RUNNING]


class Job(Base):
    """Background job (e.g. adapt every item of an instrument). Claimed atomically by a worker thread."""
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    instrument_id: Mapped[int | None] = mapped_column(ForeignKey("instruments.id", ondelete="CASCADE"), nullable=True)
    kind: Mapped[str] = mapped_column(String(32), default="adapt_instrument")
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(16), default=JobStatus.QUEUED, index=True)
    total: Mapped[int] = mapped_column(Integer, default=0)
    done: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    skipped: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[list] = mapped_column(JSON, default=list)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, default=utcnow)
    started_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    heartbeat_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    finished_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
