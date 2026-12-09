import csv
import io
import json
from typing import List, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from apps.api import models, schemas
from apps.api.database import get_db
from apps.api.security import assert_can_manage, get_current_user, get_project_or_404
from apps.api.services import (audit, candidate_out, final_candidate, item_status, project_stats, review_out)
from packages.psychometrics import engine as psy

router = APIRouter(prefix="/api/projects", tags=["projects"])

DISCLAIMER = ("AI-generated adaptations are research candidates, not clinically validated instruments. Expert "
              "validation and empirical psychometric evaluation in the target population are required before any "
              "clinical or research deployment. AI scores are evaluation signals, not clinical truth.")


def _out(p: models.Project) -> dict:
    d = {c.name: getattr(p, c.name) for c in models.Project.__table__.columns}
    d["stats"] = project_stats(p)
    return d


@router.post("", response_model=schemas.ProjectOut, status_code=201)
def create_project(body: schemas.ProjectCreate, db: Session = Depends(get_db),
                   user: models.User = Depends(get_current_user)):
    p = models.Project(**body.model_dump(), owner_id=user.id)
    db.add(p)
    db.flush()
    audit(db, user, "create", "project", p.id, p.id, name=p.name)
    db.commit()
    db.refresh(p)
    return _out(p)


@router.get("", response_model=List[schemas.ProjectOut])
def list_projects(db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    q = select(models.Project).order_by(models.Project.created_at.desc())
    if user.role != models.Role.ADMIN:
        member_ids = select(models.ProjectMember.project_id).where(models.ProjectMember.user_id == user.id)
        q = q.where(or_(models.Project.owner_id == user.id, models.Project.id.in_(member_ids)))
    return [_out(p) for p in db.scalars(q).all()]


@router.get("/{project_id}")
def get_project(project_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    p = get_project_or_404(db, project_id, user)
    return {
        "project": _out(p),
        "instruments": [{
            "id": i.id, "name": i.name, "construct": i.construct, "version": i.version, "license": i.license,
            "response_options": i.response_options, "translated_response_options": i.translated_response_options,
            "items": [{"id": it.id, "item_number": it.item_number, "original_text": it.original_text,
                       "construct": it.construct, "status": item_status(it), "candidate_count": len(it.candidates),
                       "best_reward": max((c.total_reward for c in it.candidates), default=None)}
                      for it in i.items],
        } for i in p.instruments],
        "disclaimer": DISCLAIMER,
    }


@router.patch("/{project_id}", response_model=schemas.ProjectOut)
def update_project(project_id: int, body: schemas.ProjectUpdate, db: Session = Depends(get_db),
                   user: models.User = Depends(get_current_user)):
    p = get_project_or_404(db, project_id, user)
    assert_can_manage(user, p)
    changes = body.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(p, k, v)
    audit(db, user, "update", "project", p.id, p.id, **changes)
    db.commit()
    db.refresh(p)
    return _out(p)


@router.delete("/{project_id}", status_code=204)
def delete_project(project_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    p = get_project_or_404(db, project_id, user)
    assert_can_manage(user, p)
    audit(db, user, "delete", "project", p.id, p.id, name=p.name)
    db.delete(p)
    db.commit()
    return Response(status_code=204)


# ---------------------------------------------------------------- members
@router.get("/{project_id}/members", response_model=List[schemas.MemberOut])
def list_members(project_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    p = get_project_or_404(db, project_id, user)
    people = [p.owner] + [m.user for m in p.members]
    return [{"user_id": u.id, "email": u.email, "full_name": u.full_name, "role": u.role} for u in people]


@router.post("/{project_id}/members", response_model=schemas.MemberOut, status_code=201)
def add_member(project_id: int, body: schemas.MemberAdd, db: Session = Depends(get_db),
               user: models.User = Depends(get_current_user)):
    p = get_project_or_404(db, project_id, user)
    assert_can_manage(user, p)
    target = db.scalar(select(models.User).where(models.User.email == body.email.lower()))
    if not target:
        raise HTTPException(404, "No user with that email; they must register first")
    if target.id == p.owner_id or any(m.user_id == target.id for m in p.members):
        raise HTTPException(409, "User is already a project member")
    db.add(models.ProjectMember(project_id=p.id, user_id=target.id))
    audit(db, user, "add_member", "project", p.id, p.id, member_id=target.id)
    db.commit()
    return {"user_id": target.id, "email": target.email, "full_name": target.full_name, "role": target.role}


@router.delete("/{project_id}/members/{user_id}", status_code=204)
def remove_member(project_id: int, user_id: int, db: Session = Depends(get_db),
                  user: models.User = Depends(get_current_user)):
    p = get_project_or_404(db, project_id, user)
    assert_can_manage(user, p)
    m = next((m for m in p.members if m.user_id == user_id), None)
    if not m:
        raise HTTPException(404, "Member not found")
    db.delete(m)
    audit(db, user, "remove_member", "project", p.id, p.id, member_id=user_id)
    db.commit()
    return Response(status_code=204)


# ---------------------------------------------------------------- reviews / audit / agreement
def _all_candidates(p: models.Project):
    for inst in p.instruments:
        for item in inst.items:
            for c in item.candidates:
                yield inst, item, c


@router.get("/{project_id}/reviews")
def project_reviews(project_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    p = get_project_or_404(db, project_id, user)
    out = []
    for _, item, c in _all_candidates(p):
        for r in c.reviews:
            out.append({**review_out(r), "item_id": item.id, "item_number": item.item_number,
                        "candidate_version": c.version, "adapted_text": c.adapted_text})
    return sorted(out, key=lambda r: r["created_at"], reverse=True)


@router.get("/{project_id}/audit")
def project_audit(project_id: int, limit: int = Query(200, ge=1, le=2000), db: Session = Depends(get_db),
                  user: models.User = Depends(get_current_user)):
    get_project_or_404(db, project_id, user)
    rows = db.scalars(select(models.AuditLog).where(models.AuditLog.project_id == project_id)
                      .order_by(models.AuditLog.id.desc()).limit(limit)).all()
    names = {u.id: u.full_name for u in db.scalars(
        select(models.User).where(models.User.id.in_({r.user_id for r in rows if r.user_id})))}
    return [{**{c.name: getattr(r, c.name) for c in models.AuditLog.__table__.columns},
             "user_name": names.get(r.user_id)} for r in rows]


def validity_summary(p: models.Project) -> dict:
    """Content validity (CVI) and inter-rater agreement computed from expert reviews."""
    cvi_ratings, decisions, overall = [], [], []
    for _, item, c in _all_candidates(p):
        for r in c.reviews:
            decisions.append({"subject": c.id, "rater": r.reviewer_id, "value": r.decision})
            overall.append({"subject": c.id, "rater": r.reviewer_id, "value": r.overall_rating})
    for inst in p.instruments:
        for item in inst.items:
            target = final_candidate(item) or max(
                (c for c in item.candidates if c.reviews), key=lambda c: c.version, default=None)
            if not target:
                continue
            latest = {}
            for r in target.reviews:  # latest rating per reviewer
                latest[r.reviewer_id] = r.psychometric_rating
            cvi_ratings += [{"item": f"{inst.name} #{item.item_number}", "rating": v} for v in latest.values()]
    return {
        # Construct-preservation ratings on a 1-5 scale; 4-5 counts as relevant.
        "content_validity": psy.content_validity(cvi_ratings, relevant_threshold=4),
        "decision_agreement": psy.rater_agreement(decisions, models.Decision.ALL),
        "overall_rating_agreement": psy.rater_agreement(overall, [1, 2, 3, 4, 5]),
    }


@router.get("/{project_id}/validity")
def project_validity(project_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return validity_summary(get_project_or_404(db, project_id, user))


# ---------------------------------------------------------------- exports
def build_report(p: models.Project) -> dict:
    instruments = []
    for inst in p.instruments:
        items = []
        for item in inst.items:
            final = final_candidate(item)
            items.append({
                "item_number": item.item_number, "original_text": item.original_text, "construct": item.construct,
                "status": item_status(item),
                "final_adaptation": candidate_out(final) if final else None,
                "history": [{"version": c.version, "origin": c.origin, "parent_id": c.parent_id, "status": c.status,
                             "adapted_text": c.adapted_text, "back_translation": c.back_translation,
                             "total_reward": c.total_reward, "created_at": c.created_at,
                             "reviews": [review_out(r) for r in c.reviews]} for c in item.candidates],
                "runs": [{"id": r.id, "provider": r.provider, "model_version": r.model_version,
                          "created_at": r.created_at, "evidence_ids": [e.get("id") for e in r.evidence]}
                         for r in item.runs],
            })
        instruments.append({"name": inst.name, "version": inst.version, "construct": inst.construct,
                            "license": inst.license, "response_options": inst.response_options,
                            "translated_response_options": inst.translated_response_options, "items": items})
    latest_reports = []
    for ds in p.datasets:
        if ds.reports:
            latest_reports.append({"dataset": ds.name, "results": ds.reports[-1].results})
    return {"project": _out(p), "disclaimer": DISCLAIMER, "instruments": instruments,
            "validity": validity_summary(p), "psychometrics": latest_reports}


def _csv(report: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["instrument", "item_number", "construct", "original_text", "status", "final_adapted_text",
                "back_translation", "cultural_rationale", "semantic", "cultural", "linguistic", "psychometric",
                "risk", "total_reward", "origin", "n_reviews", "versions"])
    for inst in report["instruments"]:
        for it in inst["items"]:
            f = it["final_adaptation"] or {}
            w.writerow([inst["name"], it["item_number"], it["construct"], it["original_text"], it["status"],
                        f.get("adapted_text", ""), f.get("back_translation", ""), f.get("cultural_rationale", ""),
                        f.get("score_semantic", ""), f.get("score_cultural", ""), f.get("score_linguistic", ""),
                        f.get("score_psychometric", ""), f.get("penalty_risk", ""), f.get("total_reward", ""),
                        f.get("origin", ""), len(f.get("reviews", [])), len(it["history"])])
    return buf.getvalue()


def _markdown(report: dict) -> str:
    p = report["project"]
    lines = [f"# Adaptation Report: {p['name']}", "",
             f"- Source → target: {p['source_language']} → {p['target_language']}",
             f"- Population: {p['target_population']} ({p['region']})", f"- Status: {p['status']}", "",
             f"> {report['disclaimer']}", ""]
    for inst in report["instruments"]:
        lines += [f"## {inst['name']} (v{inst['version']})", ""]
        if inst.get("translated_response_options"):
            lines += ["Response options: " + " | ".join(inst["translated_response_options"]), ""]
        lines += ["| # | Original | Final adaptation | Back-translation | Reward | Status |",
                  "|---|---|---|---|---|---|"]
        for it in inst["items"]:
            f = it["final_adaptation"] or {}
            esc = lambda s: (s or "").replace("|", "\\|")  # noqa: E731
            lines.append(f"| {it['item_number']} | {esc(it['original_text'])} | {esc(f.get('adapted_text'))} | "
                         f"{esc(f.get('back_translation'))} | {f.get('total_reward', '')} | {it['status']} |")
        lines.append("")
    v = report["validity"]
    cvi = v["content_validity"]
    lines += ["## Expert validation", "",
              f"- S-CVI/Ave: {cvi['s_cvi_ave']}  S-CVI/UA: {cvi['s_cvi_ua']} — {cvi['interpretation']}",
              f"- Decision agreement: {v['decision_agreement']['method']} κ = {v['decision_agreement']['kappa']} "
              f"({v['decision_agreement']['interpretation']})", ""]
    for rep in report["psychometrics"]:
        rel = rep["results"]["reliability"]
        lines += [f"## Pilot psychometrics: {rep['dataset']}", "",
                  f"- n = {rel['sample_size']}, items = {rel['items_count']}",
                  f"- Cronbach's α = {rel['cronbach_alpha']} (95% CI {rel['alpha_ci95']}) — {rel['interpretation']}",
                  f"- McDonald's ω = {rel['mcdonald_omega']}", ""]
    return "\n".join(lines)


@router.get("/{project_id}/report")
def export_report(project_id: int, format: Literal["json", "csv", "markdown"] = "json",
                  db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    p = get_project_or_404(db, project_id, user)
    report = build_report(p)
    audit(db, user, "export_report", "project", p.id, p.id, format=format)
    db.commit()
    slug = "".join(ch if ch.isalnum() else "_" for ch in p.name.lower())[:60]
    if format == "csv":
        return Response("﻿" + _csv(report), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{slug}_adaptation.csv"'})
    if format == "markdown":
        return Response(_markdown(report), media_type="text/markdown; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{slug}_report.md"'})
    return report


@router.get("/{project_id}/preferences", summary="Preference pairs (DPO format) derived from expert reviews")
def export_preferences(project_id: int, db: Session = Depends(get_db),
                       user: models.User = Depends(get_current_user)):
    p = get_project_or_404(db, project_id, user)
    lines = []
    for inst in p.instruments:
        for item in inst.items:
            rated = []
            for c in item.candidates:
                if c.reviews:
                    mean = sum(r.overall_rating for r in c.reviews) / len(c.reviews)
                    rated.append((mean, c))
            rated.sort(key=lambda x: -x[0])
            prompt = (f"Adapt the {p.source_language} assessment item \"{item.original_text}\" (construct: "
                      f"{item.construct}) into {p.target_language} for {p.target_population}.")
            for i in range(len(rated)):
                for j in range(i + 1, len(rated)):
                    (sa, a), (sb, b) = rated[i], rated[j]
                    if sa - sb >= 1.0:  # require a clear human preference margin
                        lines.append(json.dumps({
                            "prompt": prompt, "chosen": a.adapted_text, "rejected": b.adapted_text,
                            "chosen_rating": round(sa, 2), "rejected_rating": round(sb, 2),
                            "item_id": item.id, "chosen_id": a.id, "rejected_id": b.id,
                            "chosen_ai_reward": a.total_reward, "rejected_ai_reward": b.total_reward,
                        }, ensure_ascii=False))
    audit(db, user, "export_preferences", "project", p.id, p.id, pairs=len(lines))
    db.commit()
    return Response("\n".join(lines) + ("\n" if lines else ""), media_type="application/x-ndjson",
                    headers={"Content-Disposition": f'attachment; filename="project_{p.id}_preferences.jsonl"'})
