from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from apps.api import models, schemas
from apps.api.database import get_db
from apps.api.security import get_current_user, get_project_or_404, require_roles
from apps.api.services import (AIServices, apply_scores, audit, build_request, candidate_out, collect_feedback,
                               ai_dep, next_version, persist_result, project_of_item, score_candidate)
from packages.ingestion.extractor import IngestionError, parse_items_from_text
from packages.llm.base import ProviderError

router = APIRouter(prefix="/api", tags=["adaptation"])
reviewer = require_roles(*models.Role.REVIEWERS)


def _item(db: Session, item_id: int, user: models.User) -> models.Item:
    item = db.get(models.Item, item_id)
    if not item:
        raise HTTPException(404, "Item not found")
    get_project_or_404(db, project_of_item(item).id, user)
    return item


def _candidate(db: Session, cand_id: int, user: models.User) -> models.Candidate:
    c = db.get(models.Candidate, cand_id)
    if not c:
        raise HTTPException(404, "Adaptation not found")
    get_project_or_404(db, project_of_item(c.item).id, user)
    return c


def _run_out(r: models.AdaptationRun) -> dict:
    return {c.name: getattr(r, c.name) for c in models.AdaptationRun.__table__.columns}


@router.get("/items/{item_id}", response_model=schemas.ItemDetail)
def get_item(item_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    item = _item(db, item_id, user)
    d = {c.name: getattr(item, c.name) for c in models.Item.__table__.columns}
    d["candidates"] = [candidate_out(c) for c in item.candidates]
    d["runs"] = [_run_out(r) for r in sorted(item.runs, key=lambda r: r.id, reverse=True)]
    return d


def _adapt(db: Session, item: models.Item, user: models.User, ai: AIServices, body: schemas.AdaptRequest,
           with_feedback: bool) -> dict:
    project = project_of_item(item)
    req = build_request(item, project, num_candidates=body.num_candidates or ai.settings.num_candidates,
                        target_population=body.target_population, reading_level=body.reading_level,
                        feedback=collect_feedback(item) if with_feedback else [])
    result = ai.orchestrator.run(req)
    run, created = persist_result(db, item, result, user, ai.weights.as_dict())
    if project.status in ("DRAFT", "ADAPTING"):
        project.status = "REVIEWING"
    audit(db, user, "adapt", "item", item.id, project.id, run_id=run.id, provider=run.model_version,
          candidates=[c.id for c in created], feedback_items=len(req.expert_feedback))
    db.commit()
    db.refresh(run)
    return {"run": _run_out(run), "candidates": [candidate_out(c) for c in created]}


@router.post("/items/{item_id}/adapt", response_model=schemas.AdaptResponse, status_code=201)
def adapt_item(item_id: int, body: schemas.AdaptRequest = schemas.AdaptRequest(), db: Session = Depends(get_db),
               user: models.User = Depends(get_current_user), ai: AIServices = Depends(ai_dep)):
    return _adapt(db, _item(db, item_id, user), user, ai, body, with_feedback=True)


@router.post("/adaptations/{candidate_id}/regenerate", response_model=schemas.AdaptResponse, status_code=201,
             summary="Run the agents again for this candidate's item, feeding back expert reviews")
def regenerate(candidate_id: int, body: schemas.AdaptRequest = schemas.AdaptRequest(),
               db: Session = Depends(get_db), user: models.User = Depends(get_current_user),
               ai: AIServices = Depends(ai_dep)):
    c = _candidate(db, candidate_id, user)
    return _adapt(db, c.item, user, ai, body, with_feedback=True)


@router.post("/items/{item_id}/candidates", response_model=schemas.CandidateOut, status_code=201,
             summary="Add an expert-authored adaptation (scored by the reward engine)")
def add_manual_candidate(item_id: int, body: schemas.ManualCandidate, db: Session = Depends(get_db),
                         user: models.User = Depends(reviewer), ai: AIServices = Depends(ai_dep)):
    item = _item(db, item_id, user)
    if body.parent_id is not None:
        parent = db.get(models.Candidate, body.parent_id)
        if not parent or parent.item_id != item.id:
            raise HTTPException(422, "parent_id must refer to a candidate of the same item")
    return _create_expert_version(db, item, user, ai, body.adapted_text, body.back_translation,
                                  body.cultural_rationale, body.parent_id, [])


def _create_expert_version(db, item, user, ai, text, back, rationale, parent_id, evidence_ids) -> dict:
    project = project_of_item(item)
    cand = models.Candidate(item_id=item.id, parent_id=parent_id, version=next_version(db, item.id), origin="EXPERT",
                            adapted_text=text.strip(), back_translation=(back or "").strip(),
                            cultural_rationale=(rationale or "").strip(), risks=[], evidence_ids=evidence_ids,
                            confidence=1.0, created_by=user.id)
    apply_scores(cand, score_candidate(ai, item, project, cand))
    db.add(cand)
    db.flush()
    audit(db, user, "create_expert_version", "candidate", cand.id, project.id, parent_id=parent_id,
          version=cand.version)
    db.commit()
    db.refresh(cand)
    return candidate_out(cand)


@router.get("/adaptations/{candidate_id}", response_model=schemas.CandidateOut)
def get_adaptation(candidate_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return candidate_out(_candidate(db, candidate_id, user))


@router.put("/adaptations/{candidate_id}", response_model=schemas.CandidateOut, status_code=201,
            summary="Expert edit: creates a new version; the original is never overwritten")
def edit_adaptation(candidate_id: int, body: schemas.CandidateEdit, db: Session = Depends(get_db),
                    user: models.User = Depends(reviewer), ai: AIServices = Depends(ai_dep)):
    c = _candidate(db, candidate_id, user)
    return _create_expert_version(
        db, c.item, user, ai, body.adapted_text,
        body.back_translation if body.back_translation is not None else c.back_translation,
        body.cultural_rationale if body.cultural_rationale is not None else c.cultural_rationale,
        c.id, list(c.evidence_ids or []))


@router.get("/adaptations/{candidate_id}/history", response_model=List[schemas.CandidateOut])
def adaptation_history(candidate_id: int, db: Session = Depends(get_db),
                       user: models.User = Depends(get_current_user)):
    """Lineage from the root version to this candidate (Original → AI v1 → Expert revision → ...)."""
    c = _candidate(db, candidate_id, user)
    chain, seen = [], set()
    while c is not None and c.id not in seen:
        seen.add(c.id)
        chain.append(c)
        c = db.get(models.Candidate, c.parent_id) if c.parent_id else None
    return [candidate_out(x) for x in reversed(chain)]


@router.post("/adaptations/{candidate_id}/review", response_model=schemas.CandidateOut, status_code=201)
def review_adaptation(candidate_id: int, body: schemas.ReviewCreate, db: Session = Depends(get_db),
                      user: models.User = Depends(reviewer)):
    c = _candidate(db, candidate_id, user)
    project = project_of_item(c.item)
    review = models.ExpertReview(candidate_id=c.id, reviewer_id=user.id, **body.model_dump())
    db.add(review)
    new_status = models.Decision.TO_STATUS[body.decision]
    old_status = c.status
    if new_status == models.CandidateStatus.APPROVED:
        # one approved version per item: earlier approvals become superseded (kept for history)
        for other in c.item.candidates:
            if other.id != c.id and other.status == models.CandidateStatus.APPROVED:
                other.status = models.CandidateStatus.SUPERSEDED
                audit(db, user, "supersede", "candidate", other.id, project.id, by=c.id)
    c.status = new_status
    db.flush()
    audit(db, user, "review", "candidate", c.id, project.id, review_id=review.id, decision=body.decision,
          old_status=old_status, new_status=new_status, flags=body.flags)
    db.commit()
    db.refresh(c)
    return candidate_out(c)


@router.post("/adaptations/{candidate_id}/evaluate", response_model=schemas.ScoresOut)
def evaluate_adaptation(candidate_id: int, db: Session = Depends(get_db),
                        user: models.User = Depends(get_current_user), ai: AIServices = Depends(ai_dep)):
    """Re-run the reward engine (e.g. after knowledge-base updates). Previous scores are kept in the audit log."""
    c = _candidate(db, candidate_id, user)
    project = project_of_item(c.item)
    previous = {k: getattr(c, k) for k in ("score_semantic", "score_cultural", "score_linguistic",
                                           "score_psychometric", "penalty_risk", "total_reward")}
    apply_scores(c, score_candidate(ai, c.item, project, c))
    audit(db, user, "re_evaluate", "candidate", c.id, project.id, previous=previous)
    db.commit()
    return _scores(c)


def _scores(c: models.Candidate) -> dict:
    return {k: getattr(c, k) for k in ("score_semantic", "score_cultural", "score_linguistic", "score_psychometric",
                                       "penalty_risk", "total_reward", "score_details")}


@router.get("/adaptations/{candidate_id}/scores", response_model=schemas.ScoresOut)
def get_scores(candidate_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return _scores(_candidate(db, candidate_id, user))


@router.post("/quick-adapt", summary="Adapt pasted items without creating a project (nothing is stored)")
def quick_adapt(body: schemas.QuickAdaptRequest, user: models.User = Depends(get_current_user),
                ai: AIServices = Depends(ai_dep)):
    from packages.llm.base import AdaptationRequest
    try:
        ext = parse_items_from_text(body.raw_text, body.name, body.construct)
    except IngestionError as e:
        raise HTTPException(422, str(e))
    if len(ext.items) > 30:
        raise HTTPException(422, "Quick adapt supports at most 30 items; create a project for larger instruments")
    results = []
    for it in ext.items:
        req = AdaptationRequest(source_text=it.original_text, construct=it.construct or ext.construct,
                                target_language=body.target_language, target_population=body.target_population,
                                instrument_name=ext.name, response_options=it.response_options, num_candidates=1)
        entry = {"item_number": it.item_number, "original_text": it.original_text, "construct": req.construct}
        try:
            res = ai.orchestrator.run(req)
            top = res.candidates[0]
            entry.update(adapted_text=top.candidate.adapted_text, back_translation=top.candidate.back_translation,
                         independent_back_translation=top.candidate.independent_back_translation,
                         origin=top.candidate.origin,
                         cultural_rationale=top.candidate.cultural_rationale, risks=top.candidate.risks,
                         scores=top.scores, evidence=[{"id": e["id"], "title": e["title"], "source": e["source"]}
                                                      for e in res.evidence], error=None)
        except ProviderError as e:
            entry.update(adapted_text=None, error=str(e))
        results.append(entry)
    try:
        options = ai.translate_options(ext.response_options, body.target_language)
    except ProviderError:
        options = None
    return {"instrument_name": ext.name, "construct": ext.construct, "provider": ai.provider.model_version,
            "response_options": ext.response_options, "translated_response_options": options,
            "total_items": len(results), "items": results, "warnings": ext.warnings}
