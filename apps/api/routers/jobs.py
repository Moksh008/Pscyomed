from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from apps.api import models
from apps.api.database import get_db
from apps.api.models import JobStatus
from apps.api.security import get_current_user, get_project_or_404
from apps.api.services import audit

router = APIRouter(prefix="/api", tags=["jobs"])


class AdaptAllRequest(BaseModel):
    force: bool = Field(False, description="Re-adapt items that already have candidates")
    num_candidates: Optional[int] = Field(default=None, ge=1, le=5)


def job_out(j: models.Job) -> dict:
    d = {c.name: getattr(j, c.name) for c in models.Job.__table__.columns}
    d["progress"] = round((j.done + j.failed + j.skipped) / j.total, 3) if j.total else 0.0
    return d


@router.post("/instruments/{instrument_id}/adapt-all", status_code=202,
             summary="Queue background adaptation of every item in an instrument")
def adapt_all(instrument_id: int, body: AdaptAllRequest = AdaptAllRequest(), db: Session = Depends(get_db),
              user: models.User = Depends(get_current_user)):
    inst = db.get(models.Instrument, instrument_id)
    if not inst:
        raise HTTPException(404, "Instrument not found")
    get_project_or_404(db, inst.project_id, user)
    active = db.scalar(select(models.Job).where(models.Job.instrument_id == inst.id,
                                                models.Job.status.in_(JobStatus.ACTIVE)))
    if active:
        raise HTTPException(409, f"Job #{active.id} is already running for this instrument")
    job = models.Job(project_id=inst.project_id, instrument_id=inst.id, params=body.model_dump(),
                     total=len(inst.items), created_by=user.id)
    db.add(job)
    db.flush()
    audit(db, user, "queue_job", "job", job.id, inst.project_id, instrument_id=inst.id, **body.model_dump())
    db.commit()
    db.refresh(job)
    return job_out(job)


def _job(db: Session, job_id: int, user: models.User) -> models.Job:
    job = db.get(models.Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    get_project_or_404(db, job.project_id, user)
    return job


@router.get("/jobs/{job_id}")
def get_job(job_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return job_out(_job(db, job_id, user))


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    job = _job(db, job_id, user)
    if job.status not in JobStatus.ACTIVE:
        raise HTTPException(409, f"Job is already {job.status.lower()}")
    job.status = JobStatus.CANCELLED
    audit(db, user, "cancel_job", "job", job.id, job.project_id)
    db.commit()
    db.refresh(job)
    return job_out(job)


@router.get("/projects/{project_id}/jobs", response_model=List[dict])
def project_jobs(project_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    get_project_or_404(db, project_id, user)
    jobs = db.scalars(select(models.Job).where(models.Job.project_id == project_id)
                      .order_by(models.Job.id.desc()).limit(50)).all()
    return [job_out(j) for j in jobs]
