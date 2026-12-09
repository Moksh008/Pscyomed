"""Model-agnostic LLM interface (PRD §45)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


class ProviderError(RuntimeError):
    """The model provider failed (network, auth, refusal, malformed output)."""


class ProviderUnsupported(ProviderError):
    """The provider cannot handle this request (e.g. offline generator has no template)."""


@dataclass
class AdaptationRequest:
    source_text: str
    construct: str
    target_language: str = "Hindi"
    target_population: str = "Indian university students"
    region: str = "India"
    source_language: str = "English"
    instrument_name: str = ""
    response_options: List[str] = field(default_factory=list)
    reading_level: str = "Plain language, comprehensible at roughly 8th-grade reading level"
    expert_feedback: List[str] = field(default_factory=list)
    num_candidates: int = 3


@dataclass
class GeneratedCandidate:
    adapted_text: str
    back_translation: str
    cultural_rationale: str
    risks: List[str] = field(default_factory=list)
    evidence_ids: List[str] = field(default_factory=list)
    confidence: float = 0.5
    origin: str = "AI"  # AI | MT (literal machine-translation baseline)
    independent_back_translation: Optional[str] = None  # filled by the orchestrator from a separate MT model


@dataclass
class CriticJudgement:
    """Agentic evaluation of one candidate (scores in [0, 1])."""
    index: int
    semantic: float
    cultural: float
    linguistic: float
    psychometric: float
    drift_risk: float
    issues: List[str] = field(default_factory=list)
    verdict: str = ""


@dataclass
class GenerationResult:
    candidates: List[GeneratedCandidate]
    prompt: str
    model_version: str
    raw: Optional[Dict[str, Any]] = None


class LLMProvider:
    name: str = "base"
    model_version: str = "base"

    def generate_candidates(self, req: AdaptationRequest, evidence: List[Dict[str, Any]]) -> GenerationResult:
        raise NotImplementedError

    def critique(self, req: AdaptationRequest, candidates: List[GeneratedCandidate],
                 evidence: List[Dict[str, Any]]) -> Optional[List[CriticJudgement]]:
        """Return LLM-judge scores, or None if this provider has no judge."""
        return None

    def translate_options(self, options: List[str], target_language: str) -> List[str]:
        raise NotImplementedError
