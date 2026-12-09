"""Shared application services: AI component container, persistence helpers, audit logging."""
from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from apps.api import models
from apps.api.config import Settings, get_settings
from apps.api.database import get_db
from packages.agents.orchestrator import AgentOrchestrator, PipelineResult
from packages.embeddings import get_embedder
from packages.llm import AdaptationRequest, LLMProvider, ProviderError, build_provider
from packages.llm.translator import TranslationUnavailable, build_translator
from packages.rag.knowledge_base import CulturalKnowledgeBase
from packages.rewards.evaluator import MultiDimensionalRewardEngine, RewardWeights

log = logging.getLogger("indopsyche")


class AIServices:
    def __init__(self, settings: Settings, provider: Optional[LLMProvider] = None):
        self.settings = settings
        self.embedder = get_embedder(settings.embedding_model or None)
        self.kb = CulturalKnowledgeBase(embedder=self.embedder)
        if provider is None:
            kwargs: Dict[str, Any] = {}
            if settings.llm_provider in ("ollama", "auto"):
                kwargs = dict(base_url=settings.ollama_url, model=settings.ollama_model,
                              timeout=settings.llm_timeout_seconds, critic_enabled=settings.llm_critic,
                              num_ctx=settings.ollama_num_ctx)
            elif settings.llm_provider == "transformers":
                kwargs = dict(model_id=settings.hf_model, adapter_path=settings.hf_adapter_path,
                              critic_enabled=settings.llm_critic)
            provider = build_provider(settings.llm_provider, **kwargs)
        self.provider = provider
        self.translator = build_translator(settings.translator)
        self.weights = RewardWeights(settings.weight_semantic, settings.weight_cultural, settings.weight_linguistic,
                                     settings.weight_psychometric, settings.weight_risk)
        self.reward_engine = MultiDimensionalRewardEngine(self.weights, self.embedder)
        self.orchestrator = AgentOrchestrator(self.kb, self.provider, self.reward_engine, self.translator,
                                              include_mt_baseline=settings.include_mt_baseline)

    def translate_options(self, options: List[str], target_language: str, source_language: str = "English") -> List[str]:
        """Response-option translation: LLM provider first, machine translation as the free fallback."""
        try:
            return self.provider.translate_options(options, target_language)
        except ProviderError as first:
            if not self.translator.supports(source_language, target_language):
                raise first
            labels, scores = [], []
            for opt in options:
                m = re.match(r"^\s*(.*?)\s*(\(\s*\d+\s*\))?\s*$", opt)
                labels.append(m.group(1) if m else opt)
                scores.append((m.group(2) or "") if m else "")
            try:
                out = self.translator.translate(labels, source_language, target_language)
            except TranslationUnavailable:
                raise first
            return [f"{t} {sc}".strip() for t, sc in zip(out, scores)]

    def status(self) -> Dict[str, Any]:
        info: Dict[str, Any] = {"llm_provider": self.provider.model_version, "translator": self.translator.name,
                                "embeddings": self.settings.embedding_model if self.embedder.available else None}
        ollama = getattr(self.provider, "ollama", None) or (self.provider if self.provider.name == "ollama" else None)
        if ollama is not None:
            info["ollama"] = {"url": ollama.base_url, "model": ollama.model, **ollama.health()}
        return info

    def load_knowledge_documents(self, db: Session) -> None:
        self.sync_knowledge(db, force=True)

    def sync_knowledge(self, db: Session, force: bool = False) -> None:
        """Keep the in-memory index consistent with the DB across worker processes (cheap signature check)."""
        KD = models.KnowledgeDocument
        sig = tuple(db.execute(select(func.count(KD.id), func.max(KD.id), func.max(KD.created_at))).one())
        if not force and sig == getattr(self, "_kb_sig", None):
            return
        kb = CulturalKnowledgeBase()
        kb.add_documents(knowledge_doc_dict(d) for d in db.scalars(select(KD)).all())
        self.kb = kb
        self.orchestrator.kb = kb
        self._kb_sig = sig


_ai: Optional[AIServices] = None


def get_ai() -> AIServices:
    global _ai
    if _ai is None:
        _ai = AIServices(get_settings())
    return _ai


def ai_dep(db: Session = Depends(get_db)) -> AIServices:
    """FastAPI dependency: AI services with the knowledge base synced to the database."""
    ai = get_ai()
    ai.sync_knowledge(db)
    return ai


def set_ai(ai: Optional[AIServices]) -> None:
    global _ai
    _ai = ai


def knowledge_doc_dict(d: models.KnowledgeDocument) -> Dict[str, Any]:
    return {"id": f"USER_{d.id}", "title": d.title, "content": d.content, "source": d.source,
            "source_type": d.source_type, "language": d.language, "region": d.region, "population": d.population,
            "domain": d.domain, "year": d.year, "keywords": d.keywords or [], "user_contributed": True}


def audit(db: Session, user: Optional[models.User], action: str, entity_type: str, entity_id: Optional[int] = None,
          project_id: Optional[int] = None, **details: Any) -> None:
    db.add(models.AuditLog(user_id=user.id if user else None, project_id=project_id, entity_type=entity_type,
                           entity_id=entity_id, action=action, details=details))


def project_of_item(item: models.Item) -> models.Project:
    return item.instrument.project


def next_version(db: Session, item_id: int) -> int:
    return (db.scalar(select(func.max(models.Candidate.version)).where(models.Candidate.item_id == item_id)) or 0) + 1


def build_request(item: models.Item, project: models.Project, *, num_candidates: int,
                  target_population: Optional[str] = None, reading_level: Optional[str] = None,
                  feedback: Optional[List[str]] = None) -> AdaptationRequest:
    req = AdaptationRequest(
        source_text=item.original_text,
        construct=item.construct or item.instrument.construct or project.construct or "Unspecified construct",
        target_language=project.target_language, target_population=target_population or project.target_population,
        region=project.region, source_language=project.source_language, instrument_name=item.instrument.name,
        response_options=list(item.response_options or item.instrument.response_options or []),
        expert_feedback=feedback or [], num_candidates=num_candidates)
    if reading_level:
        req.reading_level = reading_level
    return req


def collect_feedback(item: models.Item) -> List[str]:
    """Expert comments and flags on previous candidates, fed back to the adaptation agent."""
    out = []
    for c in item.candidates:
        for r in c.reviews:
            parts = [f"v{c.version} '{c.adapted_text}' was rated {r.overall_rating}/5 ({r.decision})"]
            if r.flags:
                parts.append("flags: " + ", ".join(r.flags))
            if r.comments:
                parts.append(f"comment: {r.comments}")
            out.append("; ".join(parts))
    return out[-10:]


def persist_result(db: Session, item: models.Item, result: PipelineResult, user: models.User,
                   weights: Dict[str, float]) -> tuple[models.AdaptationRun, List[models.Candidate]]:
    run = models.AdaptationRun(
        item_id=item.id, provider=result.provider, model_version=result.model_version,
        target_language=result.request.target_language, target_population=result.request.target_population,
        prompt=result.prompt, evidence=[{k: v for k, v in e.items() if k != "keywords"} for e in result.evidence],
        reward_weights=weights, created_by=user.id,
        translator=result.translator,
        critic_summary=("LLM critic agent + heuristic evaluators" if result.critic_used else "Heuristic evaluators only")
        + (f". Notes: {' '.join(result.notes)}" if result.notes else ""))
    db.add(run)
    db.flush()
    version = next_version(db, item.id)
    created = []
    for sc in result.candidates:
        c, s = sc.candidate, sc.scores
        cand = models.Candidate(
            item_id=item.id, run_id=run.id, version=version, origin=c.origin, adapted_text=c.adapted_text,
            back_translation=c.back_translation, independent_back_translation=c.independent_back_translation,
            cultural_rationale=c.cultural_rationale, risks=c.risks,
            evidence_ids=c.evidence_ids, confidence=c.confidence, critic_notes=sc.critic_notes,
            score_semantic=s["score_semantic"], score_cultural=s["score_cultural"],
            score_linguistic=s["score_linguistic"], score_psychometric=s["score_psychometric"],
            penalty_risk=s["penalty_risk"], total_reward=s["total_reward"], score_details=s["details"],
            rank=sc.rank, created_by=user.id)
        version += 1
        db.add(cand)
        created.append(cand)
    db.flush()
    return run, created


def apply_scores(cand: models.Candidate, s: Dict[str, Any]) -> None:
    cand.score_semantic = s["score_semantic"]
    cand.score_cultural = s["score_cultural"]
    cand.score_linguistic = s["score_linguistic"]
    cand.score_psychometric = s["score_psychometric"]
    cand.penalty_risk = s["penalty_risk"]
    cand.total_reward = s["total_reward"]
    cand.score_details = s["details"]


def score_candidate(ai: AIServices, item: models.Item, project: models.Project, cand: models.Candidate,
                    evidence: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    from packages.llm.base import GeneratedCandidate
    req = build_request(item, project, num_candidates=1)
    if evidence is None:
        evidence = ai.orchestrator.research(req)
    gc = GeneratedCandidate(cand.adapted_text, cand.back_translation, cand.cultural_rationale, list(cand.risks or []),
                            list(cand.evidence_ids or []), cand.confidence, origin=cand.origin,
                            independent_back_translation=cand.independent_back_translation)
    if not gc.independent_back_translation:
        ai.orchestrator.back_translate(req, [gc])
        cand.independent_back_translation = gc.independent_back_translation
    return ai.orchestrator.score(req, gc, evidence)


def candidate_out(c: models.Candidate) -> Dict[str, Any]:
    return {
        **{col.name: getattr(c, col.name) for col in models.Candidate.__table__.columns},
        "reviews": [review_out(r) for r in c.reviews],
    }


def review_out(r: models.ExpertReview) -> Dict[str, Any]:
    d = {col.name: getattr(r, col.name) for col in models.ExpertReview.__table__.columns}
    d["reviewer_name"] = r.reviewer.full_name if r.reviewer else None
    return d


def item_status(item: models.Item) -> str:
    statuses = {c.status for c in item.candidates}
    if models.CandidateStatus.APPROVED in statuses:
        return "APPROVED"
    if models.CandidateStatus.REVISION_REQUESTED in statuses:
        return "NEEDS_REVISION"
    if item.candidates:
        return "IN_REVIEW"
    return "NOT_STARTED"


def project_stats(project: models.Project) -> Dict[str, int]:
    stats = dict(instruments=len(project.instruments), items=0, items_with_candidates=0, approved_items=0,
                 items_needing_revision=0, rejected_candidates=0, reviews=0)
    for inst in project.instruments:
        for item in inst.items:
            stats["items"] += 1
            st = item_status(item)
            if item.candidates:
                stats["items_with_candidates"] += 1
            if st == "APPROVED":
                stats["approved_items"] += 1
            elif st == "NEEDS_REVISION":
                stats["items_needing_revision"] += 1
            for c in item.candidates:
                stats["rejected_candidates"] += c.status == models.CandidateStatus.REJECTED
                stats["reviews"] += len(c.reviews)
    return stats


def final_candidate(item: models.Item) -> Optional[models.Candidate]:
    approved = [c for c in item.candidates if c.status == models.CandidateStatus.APPROVED]
    return max(approved, key=lambda c: c.version) if approved else None
