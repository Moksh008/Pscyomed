import datetime as dt
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from apps.api.models import Role

Str255 = Field(min_length=1, max_length=255)


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------- auth / users
class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Str255
    password: str = Field(min_length=8, max_length=128)
    organization: Optional[str] = Field(default=None, max_length=255)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserOut(ORM):
    id: int
    email: str
    full_name: str
    role: str
    organization: Optional[str]
    is_active: bool
    created_at: dt.datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserUpdate(BaseModel):
    role: Optional[Literal[tuple(Role.ALL)]] = None  # type: ignore[valid-type]
    is_active: Optional[bool] = None


# ---------------------------------------------------------------- projects
class ProjectCreate(BaseModel):
    name: str = Str255
    description: Optional[str] = Field(default=None, max_length=5000)
    source_language: str = Field(default="English", max_length=64)
    target_language: str = Field(default="Hindi", max_length=64)
    target_population: str = Field(default="Indian university students", max_length=255)
    region: str = Field(default="India", max_length=128)
    construct: Optional[str] = Field(default=None, max_length=255)


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    description: Optional[str] = Field(default=None, max_length=5000)
    target_population: Optional[str] = Field(default=None, max_length=255)
    region: Optional[str] = Field(default=None, max_length=128)
    status: Optional[Literal["DRAFT", "ADAPTING", "REVIEWING", "PILOT_TESTING", "COMPLETED"]] = None


class ProjectStats(BaseModel):
    instruments: int = 0
    items: int = 0
    items_with_candidates: int = 0
    approved_items: int = 0
    items_needing_revision: int = 0
    rejected_candidates: int = 0
    reviews: int = 0


class ProjectOut(ORM):
    id: int
    name: str
    description: Optional[str]
    source_language: str
    target_language: str
    target_population: str
    region: str
    construct: Optional[str]
    status: str
    owner_id: int
    created_at: dt.datetime
    stats: Optional[ProjectStats] = None


class MemberAdd(BaseModel):
    email: EmailStr


class MemberOut(BaseModel):
    user_id: int
    email: str
    full_name: str
    role: str


# ---------------------------------------------------------------- instruments
class ItemIn(BaseModel):
    item_number: int = Field(ge=1, le=10000)
    original_text: str = Field(min_length=1, max_length=2000)
    construct: Optional[str] = Field(default=None, max_length=255)
    response_type: str = "Likert"
    response_options: Optional[List[str]] = None


class InstrumentCreate(BaseModel):
    """Create an instrument from pasted text or an explicit item list."""
    name: str = Str255
    construct: Optional[str] = Field(default=None, max_length=255)
    version: str = "1.0"
    source: Optional[str] = Field(default=None, max_length=255)
    license: Optional[str] = Field(default=None, max_length=255)
    raw_text: Optional[str] = Field(default=None, max_length=200_000)
    items: Optional[List[ItemIn]] = Field(default=None, max_length=500)
    response_options: Optional[List[str]] = None


class ParseRequest(BaseModel):
    name: str = "Imported Instrument"
    raw_text: str = Field(min_length=1, max_length=200_000)
    construct: Optional[str] = None


class ItemOut(ORM):
    id: int
    item_number: int
    original_text: str
    construct: Optional[str]
    response_type: str
    response_options: Optional[List[str]]


class InstrumentOut(ORM):
    id: int
    project_id: int
    name: str
    version: str
    source: Optional[str]
    license: Optional[str]
    construct: Optional[str]
    source_language: str
    original_filename: Optional[str]
    response_options: Optional[List[str]]
    translated_response_options: Optional[List[str]]
    created_at: dt.datetime
    items: List[ItemOut] = []
    warnings: List[str] = []


# ---------------------------------------------------------------- adaptation
class AdaptRequest(BaseModel):
    num_candidates: Optional[int] = Field(default=None, ge=1, le=5)
    target_population: Optional[str] = Field(default=None, max_length=255)
    reading_level: Optional[str] = Field(default=None, max_length=255)


class ScoresOut(BaseModel):
    score_semantic: float
    score_cultural: float
    score_linguistic: float
    score_psychometric: float
    penalty_risk: float
    total_reward: float
    score_details: Dict[str, Any] = {}


class ReviewOut(ORM):
    id: int
    candidate_id: int
    reviewer_id: int
    reviewer_name: Optional[str] = None
    semantic_rating: int
    cultural_rating: int
    linguistic_rating: int
    psychometric_rating: int
    overall_rating: int
    decision: str
    flags: List[str]
    comments: Optional[str]
    created_at: dt.datetime


class CandidateOut(ORM):
    id: int
    item_id: int
    run_id: Optional[int]
    parent_id: Optional[int]
    version: int
    origin: str
    adapted_text: str
    back_translation: str
    independent_back_translation: Optional[str] = None
    cultural_rationale: str
    risks: List[str]
    evidence_ids: List[str]
    confidence: float
    critic_notes: Optional[str]
    score_semantic: float
    score_cultural: float
    score_linguistic: float
    score_psychometric: float
    penalty_risk: float
    total_reward: float
    score_details: Dict[str, Any]
    rank: Optional[int]
    status: str
    created_by: Optional[int]
    created_at: dt.datetime
    reviews: List[ReviewOut] = []


class RunOut(ORM):
    id: int
    item_id: int
    provider: str
    model_version: str
    target_language: str
    target_population: str
    prompt: str
    evidence: List[Dict[str, Any]]
    reward_weights: Dict[str, Any]
    critic_summary: Optional[str]
    translator: Optional[str] = None
    created_at: dt.datetime


class AdaptResponse(BaseModel):
    run: RunOut
    candidates: List[CandidateOut]


class ItemDetail(ItemOut):
    instrument_id: int
    candidates: List[CandidateOut] = []
    runs: List[RunOut] = []


class ManualCandidate(BaseModel):
    adapted_text: str = Field(min_length=1, max_length=2000)
    back_translation: str = Field(default="", max_length=2000)
    cultural_rationale: str = Field(default="", max_length=5000)
    parent_id: Optional[int] = None


class CandidateEdit(BaseModel):
    """Expert edit: creates a NEW candidate version derived from the edited one."""
    adapted_text: str = Field(min_length=1, max_length=2000)
    back_translation: Optional[str] = Field(default=None, max_length=2000)
    cultural_rationale: Optional[str] = Field(default=None, max_length=5000)


REVIEW_FLAGS = {"cultural_concern", "linguistic_concern", "construct_drift", "safety_concern", "other"}


class ReviewCreate(BaseModel):
    semantic_rating: int = Field(ge=1, le=5)
    cultural_rating: int = Field(ge=1, le=5)
    linguistic_rating: int = Field(ge=1, le=5)
    psychometric_rating: int = Field(ge=1, le=5)
    overall_rating: int = Field(ge=1, le=5)
    decision: Literal["ACCEPT", "REVISE", "REJECT"]
    flags: List[str] = []
    comments: Optional[str] = Field(default=None, max_length=5000)

    @field_validator("flags")
    @classmethod
    def _flags(cls, v):
        bad = set(v) - REVIEW_FLAGS
        if bad:
            raise ValueError(f"Unknown flags: {sorted(bad)}; allowed: {sorted(REVIEW_FLAGS)}")
        return sorted(set(v))


class QuickAdaptRequest(BaseModel):
    name: str = "Custom Questionnaire"
    raw_text: str = Field(min_length=1, max_length=50_000)
    target_language: str = "Hindi"
    target_population: str = "Indian adults"
    construct: Optional[str] = None


# ---------------------------------------------------------------- knowledge base
class KnowledgeDocIn(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    content: str = Field(min_length=20, max_length=20_000)
    source: str = Field(min_length=1, max_length=500)
    source_type: Literal["research_paper", "guideline", "lexicon", "validation_study", "other"] = "research_paper"
    language: str = "Hindi"
    region: Optional[str] = None
    population: Optional[str] = None
    domain: Optional[str] = None
    year: Optional[int] = Field(default=None, ge=1800, le=2100)
    keywords: List[str] = []


# ---------------------------------------------------------------- psychometrics
class DatasetOut(ORM):
    id: int
    project_id: int
    name: str
    columns: List[str]
    dropped_columns: List[str]
    n_respondents: int = 0
    created_at: dt.datetime


class AnalyzeRequest(BaseModel):
    dataset_id: int
    scale_min: Optional[float] = None
    scale_max: Optional[float] = None
    n_factors: Optional[int] = Field(default=None, ge=1, le=20, description="Default: parallel analysis")
    rotation: Literal["promax", "varimax", "none"] = "promax"


class ReportOut(ORM):
    id: int
    dataset_id: int
    results: Dict[str, Any]
    created_at: dt.datetime
