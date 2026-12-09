import io
from typing import List, Optional

import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from sqlalchemy.orm import Session

from apps.api import models, schemas
from apps.api.config import get_settings
from apps.api.database import get_db
from apps.api.routers.projects import validity_summary
from apps.api.security import get_current_user, get_project_or_404
from apps.api.services import audit
import numpy as np

from packages.psychometrics import efa as efa_mod
from packages.psychometrics import engine as psy

router = APIRouter(prefix="/api", tags=["psychometrics"])


def _ds_out(ds: models.PilotDataset) -> dict:
    d = {c.name: getattr(ds, c.name) for c in models.PilotDataset.__table__.columns if c.name != "data"}
    d["n_respondents"] = len(ds.data)
    return d


def _store_dataset(db: Session, project: models.Project, df: pd.DataFrame, name: str, user: models.User) -> dict:
    try:
        clean, dropped = psy.prepare_responses(df)
    except psy.PsychometricError as e:
        raise HTTPException(422, str(e))
    if len(clean) > 100_000 or clean.shape[1] > 500:
        raise HTTPException(413, "Dataset too large (max 100,000 rows × 500 items)")
    data = [[None if pd.isna(v) else float(v) for v in row] for row in clean.itertuples(index=False)]
    ds = models.PilotDataset(project_id=project.id, name=name[:255], columns=[str(c) for c in clean.columns],
                             data=data, dropped_columns=dropped, uploaded_by=user.id)
    db.add(ds)
    db.flush()
    audit(db, user, "upload_dataset", "dataset", ds.id, project.id, rows=len(data), dropped_columns=dropped)
    if project.status in ("ADAPTING", "REVIEWING"):
        project.status = "PILOT_TESTING"
    db.commit()
    db.refresh(ds)
    return _ds_out(ds)


@router.post("/psychometrics/upload", response_model=schemas.DatasetOut, status_code=201,
             summary="Upload pilot response data (CSV, one row per respondent, one column per item)")
def upload_dataset(project_id: int = Form(...), file: UploadFile = File(...), name: Optional[str] = Form(None),
                   db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    project = get_project_or_404(db, project_id, user)
    limit = get_settings().max_upload_mb * 1024 * 1024
    raw = file.file.read(limit + 1)
    if len(raw) > limit:
        raise HTTPException(413, f"File exceeds {get_settings().max_upload_mb} MB limit")
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(422, "Pilot data must be a .csv file")
    try:
        df = pd.read_csv(io.BytesIO(raw))
    except Exception as e:
        raise HTTPException(422, f"Could not parse CSV: {e}")
    return _store_dataset(db, project, df, name or file.filename or "Pilot dataset", user)


@router.post("/projects/{project_id}/datasets/synthetic", response_model=schemas.DatasetOut, status_code=201,
             summary="Create a clearly labelled SYNTHETIC dataset for demonstration")
def synthetic_dataset(project_id: int, n: int = 150, db: Session = Depends(get_db),
                      user: models.User = Depends(get_current_user)):
    project = get_project_or_404(db, project_id, user)
    k = sum(len(i.items) for i in project.instruments) or 7
    df = psy.synthetic_pilot(n=max(10, min(n, 5000)), k=min(k, 50))
    return _store_dataset(db, project, df, "SYNTHETIC demo data (not real participants)", user)


@router.get("/projects/{project_id}/datasets", response_model=List[schemas.DatasetOut])
def list_datasets(project_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return [_ds_out(d) for d in get_project_or_404(db, project_id, user).datasets]


def _dataset(db: Session, dataset_id: int, user: models.User) -> models.PilotDataset:
    ds = db.get(models.PilotDataset, dataset_id)
    if not ds:
        raise HTTPException(404, "Dataset not found")
    get_project_or_404(db, ds.project_id, user)
    return ds


@router.delete("/psychometrics/datasets/{dataset_id}", status_code=204, summary="Permanently delete pilot data")
def delete_dataset(dataset_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    ds = _dataset(db, dataset_id, user)
    if user.role != models.Role.ADMIN and ds.project.owner_id != user.id and ds.uploaded_by != user.id:
        raise HTTPException(403, "Only the uploader or project owner can delete this dataset")
    audit(db, user, "delete_dataset", "dataset", ds.id, ds.project_id, name=ds.name)
    db.delete(ds)
    db.commit()
    return Response(status_code=204)


@router.post("/psychometrics/analyze", response_model=schemas.ReportOut, status_code=201)
def analyze(body: schemas.AnalyzeRequest, db: Session = Depends(get_db),
            user: models.User = Depends(get_current_user)):
    ds = _dataset(db, body.dataset_id, user)
    df = pd.DataFrame(ds.data, columns=ds.columns, dtype=float)
    try:
        results = psy.analyze(df, body.scale_min, body.scale_max)
    except psy.PsychometricError as e:
        raise HTTPException(422, str(e))
    try:
        results["efa"] = efa_mod.efa(df, body.n_factors, body.rotation)
    except (psy.PsychometricError, np.linalg.LinAlgError) as e:
        results["efa"] = {"error": str(e)}
    results["dataset"] = {"id": ds.id, "name": ds.name, "synthetic": ds.name.startswith("SYNTHETIC")}
    results["validity"] = validity_summary(ds.project)
    report = models.PsychometricReport(dataset_id=ds.id, results=results, created_by=user.id)
    db.add(report)
    db.flush()
    audit(db, user, "analyze", "psychometric_report", report.id, ds.project_id, dataset_id=ds.id)
    db.commit()
    db.refresh(report)
    return report


@router.get("/psychometrics/{report_id}/report", response_model=schemas.ReportOut)
def get_report(report_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    rep = db.get(models.PsychometricReport, report_id)
    if not rep:
        raise HTTPException(404, "Report not found")
    get_project_or_404(db, rep.dataset.project_id, user)
    return rep


@router.get("/projects/{project_id}/psychometrics")
def project_psychometrics(project_id: int, db: Session = Depends(get_db),
                          user: models.User = Depends(get_current_user)):
    project = get_project_or_404(db, project_id, user)
    reports = [r for d in project.datasets for r in d.reports]
    latest = max(reports, key=lambda r: r.id) if reports else None
    return {"datasets": [_ds_out(d) for d in project.datasets],
            "latest_report": {"id": latest.id, "dataset_id": latest.dataset_id, "results": latest.results,
                              "created_at": latest.created_at} if latest else None,
            "validity": validity_summary(project)}
