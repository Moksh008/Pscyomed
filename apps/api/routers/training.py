"""Training-data exports for the free fine-tuning pipeline in training/ (PRD §18-19).

Records use exactly the chat format the local providers use at inference time (same system prompt, evidence
block and JSON schema), so a LoRA adapter trained on them plugs straight back into INDOPSYCHE_LLM_PROVIDER=
transformers via INDOPSYCHE_HF_ADAPTER_PATH.
"""
import json
from typing import Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from apps.api import models
from apps.api.database import get_db
from apps.api.security import get_current_user, get_project_or_404
from apps.api.services import audit, build_request, final_candidate
from packages.llm.prompts import ADAPTATION_SYSTEM, adaptation_user_prompt
from packages.llm.structured import CANDIDATES_SCHEMA, JSON_INSTRUCTION

router = APIRouter(prefix="/api", tags=["training"])


def _prompt_messages(item: models.Item, project: models.Project, evidence: List[Dict]) -> List[Dict[str, str]]:
    req = build_request(item, project, num_candidates=1)
    user = adaptation_user_prompt(req, evidence) + JSON_INSTRUCTION + json.dumps(CANDIDATES_SCHEMA)
    return [{"role": "system", "content": ADAPTATION_SYSTEM}, {"role": "user", "content": user}]


def _completion(c: models.Candidate) -> str:
    return json.dumps({"candidates": [{
        "adapted_text": c.adapted_text, "back_translation": c.back_translation or c.independent_back_translation or "",
        "cultural_rationale": c.cultural_rationale, "risks": list(c.risks or []),
        "evidence_ids": list(c.evidence_ids or []), "confidence": 0.9}]}, ensure_ascii=False)


def _evidence_for(item: models.Item, cand: Optional[models.Candidate]) -> List[Dict]:
    run = cand.run if cand is not None and cand.run is not None else (max(item.runs, key=lambda r: r.id)
                                                                     if item.runs else None)
    return list(run.evidence) if run else []


def _mean_rating(c: models.Candidate) -> Optional[float]:
    return sum(r.overall_rating for r in c.reviews) / len(c.reviews) if c.reviews else None


def build_sft(project: models.Project) -> List[Dict]:
    rows = []
    for inst in project.instruments:
        for item in inst.items:
            final = final_candidate(item)
            if final is None:
                continue
            msgs = _prompt_messages(item, project, _evidence_for(item, final))
            rows.append({"messages": msgs + [{"role": "assistant", "content": _completion(final)}],
                         "item_id": item.id, "candidate_id": final.id, "origin": final.origin})
    return rows


def build_dpo(project: models.Project, margin: float = 1.0) -> List[Dict]:
    rows = []
    for inst in project.instruments:
        for item in inst.items:
            rated = [(m, c) for c in item.candidates if (m := _mean_rating(c)) is not None]
            # approved versions rank above everything else even if unrated
            final = final_candidate(item)
            if final is not None and all(c.id != final.id for _, c in rated):
                rated.append((5.0, final))
            rated.sort(key=lambda x: -x[0])
            for i in range(len(rated)):
                for j in range(i + 1, len(rated)):
                    (sa, a), (sb, b) = rated[i], rated[j]
                    if sa - sb < margin:
                        continue
                    prompt = _prompt_messages(item, project, _evidence_for(item, a))
                    rows.append({"prompt": prompt,
                                 "chosen": [{"role": "assistant", "content": _completion(a)}],
                                 "rejected": [{"role": "assistant", "content": _completion(b)}],
                                 "item_id": item.id, "chosen_id": a.id, "rejected_id": b.id,
                                 "chosen_rating": round(sa, 2), "rejected_rating": round(sb, 2)})
    return rows


@router.get("/projects/{project_id}/training-data",
            summary="Export SFT or DPO training data (JSONL) built from expert reviews")
def training_data(project_id: int, kind: Literal["sft", "dpo"] = "sft", db: Session = Depends(get_db),
                  user: models.User = Depends(get_current_user)):
    project = get_project_or_404(db, project_id, user)
    rows = build_sft(project) if kind == "sft" else build_dpo(project)
    audit(db, user, "export_training_data", "project", project.id, project.id, kind=kind, rows=len(rows))
    db.commit()
    body = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    return Response(body, media_type="application/x-ndjson",
                    headers={"Content-Disposition": f'attachment; filename="project_{project.id}_{kind}.jsonl"',
                             "X-Record-Count": str(len(rows))})
