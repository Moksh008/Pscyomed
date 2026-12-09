"""Experiment dashboard data (PRD §44.7): model comparison and reward-model calibration against human ratings."""
from collections import defaultdict

import numpy as np
from fastapi import APIRouter, Depends
from scipy import stats
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from apps.api import models
from apps.api.database import get_db
from apps.api.security import get_current_user

router = APIRouter(prefix="/api/experiments", tags=["experiments"])

DIMENSIONS = [("semantic", "score_semantic", "semantic_rating"), ("cultural", "score_cultural", "cultural_rating"),
              ("linguistic", "score_linguistic", "linguistic_rating"),
              ("psychometric", "score_psychometric", "psychometric_rating"),
              ("overall", "total_reward", "overall_rating")]


def _spearman(x, y):
    if len(x) < 3 or len(set(x)) < 2 or len(set(y)) < 2:
        return None
    rho, p = stats.spearmanr(x, y)
    return {"rho": round(float(rho), 3), "p_value": round(float(p), 4), "n": len(x)}


@router.get("/summary")
def summary(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    q = select(models.Candidate).join(models.Item).join(models.Instrument).join(models.Project)
    if user.role != models.Role.ADMIN:
        member_ids = select(models.ProjectMember.project_id).where(models.ProjectMember.user_id == user.id)
        q = q.where(or_(models.Project.owner_id == user.id, models.Project.id.in_(member_ids)))
    cands = db.scalars(q).all()

    groups = defaultdict(list)
    for c in cands:
        key = c.run.model_version if c.run else "expert"
        groups[key].append(c)

    models_out = []
    for key, cs in sorted(groups.items()):
        reviewed = [c for c in cs if c.reviews]
        human = [np.mean([r.overall_rating for r in c.reviews]) for c in reviewed]
        decisions = [r.decision for c in reviewed for r in c.reviews]
        models_out.append({
            "model_version": key, "candidates": len(cs), "reviewed": len(reviewed),
            **{f"mean_{d}": round(float(np.mean([getattr(c, a) for c in cs])), 3) for d, a, _ in DIMENSIONS},
            "mean_risk": round(float(np.mean([c.penalty_risk for c in cs])), 3),
            "mean_human_overall": round(float(np.mean(human)), 3) if human else None,
            "acceptance_rate": round(decisions.count("ACCEPT") / len(decisions), 3) if decisions else None,
            "evidence_grounding_rate": round(float(np.mean([bool(c.evidence_ids) for c in cs])), 3),
        })

    # Reward-model calibration: does the AI score agree with expert ratings?
    calibration = {}
    for dim, ai_attr, human_attr in DIMENSIONS:
        xs, ys = [], []
        for c in cands:
            for r in c.reviews:
                xs.append(getattr(c, ai_attr))
                ys.append(getattr(r, human_attr))
        calibration[dim] = _spearman(xs, ys)

    return {"models": models_out, "calibration": calibration, "total_candidates": len(cands),
            "total_reviews": sum(len(c.reviews) for c in cands)}
