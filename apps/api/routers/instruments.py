from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from sqlalchemy.orm import Session

from apps.api import models, schemas
from apps.api.config import get_settings
from apps.api.database import get_db
from apps.api.security import get_current_user, get_project_or_404
from apps.api.services import AIServices, ai_dep, audit
from packages.ingestion.extractor import (DEFAULT_RESPONSE_OPTIONS, GAD7, ExtractedInstrument, ExtractedItem,
                                          IngestionError, ingest_document, parse_items_from_text, sample_gad7)

router = APIRouter(prefix="/api", tags=["instruments"])


def _store(db: Session, project: models.Project, ext: ExtractedInstrument, user: models.User, *,
           version: str = "1.0", source: Optional[str] = None, license: Optional[str] = None,
           filename: Optional[str] = None) -> dict:
    inst = models.Instrument(project_id=project.id, name=ext.name[:255], version=version, source=source,
                             license=license, construct=ext.construct, source_language=project.source_language,
                             original_filename=filename, response_options=ext.response_options)
    db.add(inst)
    db.flush()
    seen = set()
    for it in ext.items:
        num = it.item_number
        while num in seen:  # de-duplicate item numbers from messy documents
            num += 1
        seen.add(num)
        db.add(models.Item(instrument_id=inst.id, item_number=num, original_text=it.original_text[:2000],
                           construct=it.construct or ext.construct, response_type=it.response_type,
                           response_options=it.response_options or ext.response_options))
    if not project.construct:
        project.construct = ext.construct
    if project.status == "DRAFT":
        project.status = "ADAPTING"
    audit(db, user, "create", "instrument", inst.id, project.id, name=inst.name, items=len(ext.items),
          filename=filename)
    db.commit()
    db.refresh(inst)
    return _inst_out(inst, ext.warnings)


def _inst_out(inst: models.Instrument, warnings=()) -> dict:
    d = {c.name: getattr(inst, c.name) for c in models.Instrument.__table__.columns}
    d["items"] = inst.items
    d["warnings"] = list(warnings)
    return d


@router.post("/instruments/parse", summary="Preview item extraction from pasted text (nothing is stored)")
def parse_preview(body: schemas.ParseRequest, _: models.User = Depends(get_current_user)):
    try:
        return parse_items_from_text(body.raw_text, body.name, body.construct).to_dict()
    except IngestionError as e:
        raise HTTPException(422, str(e))


@router.post("/projects/{project_id}/instruments", response_model=schemas.InstrumentOut, status_code=201)
def create_instrument(project_id: int, body: schemas.InstrumentCreate, db: Session = Depends(get_db),
                      user: models.User = Depends(get_current_user)):
    project = get_project_or_404(db, project_id, user)
    try:
        if body.items:
            options = body.response_options or list(DEFAULT_RESPONSE_OPTIONS)
            construct = body.construct or project.construct or "Unspecified construct"
            ext = ExtractedInstrument(body.name, construct, options, [
                ExtractedItem(i.item_number, i.original_text.strip(), i.construct or construct, i.response_type,
                              i.response_options or options) for i in body.items])
        elif body.raw_text:
            ext = parse_items_from_text(body.raw_text, body.name, body.construct)
            if body.response_options:
                ext.response_options = body.response_options
                for it in ext.items:
                    it.response_options = body.response_options
        else:
            raise HTTPException(422, "Provide either 'items' or 'raw_text'")
    except IngestionError as e:
        raise HTTPException(422, str(e))
    return _store(db, project, ext, user, version=body.version, source=body.source, license=body.license)


@router.post("/projects/{project_id}/instruments/upload", response_model=schemas.InstrumentOut, status_code=201)
def upload_instrument(project_id: int, file: UploadFile = File(...), name: Optional[str] = Form(None),
                            construct: Optional[str] = Form(None), license: Optional[str] = Form(None),
                            db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    project = get_project_or_404(db, project_id, user)
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File exceeds {get_settings().max_upload_mb} MB limit")
    if not data:
        raise HTTPException(422, "Uploaded file is empty")
    filename = (file.filename or "upload.txt").replace("\\", "/").rsplit("/", 1)[-1]
    try:
        ext = ingest_document(data, filename, name, construct)
    except IngestionError as e:
        raise HTTPException(422, str(e))
    return _store(db, project, ext, user, filename=filename, license=license)


@router.post("/projects/{project_id}/instruments/sample", response_model=schemas.InstrumentOut, status_code=201,
             summary="Add the public-domain GAD-7 as a starting instrument")
def add_sample_instrument(project_id: int, db: Session = Depends(get_db),
                          user: models.User = Depends(get_current_user)):
    project = get_project_or_404(db, project_id, user)
    return _store(db, project, sample_gad7(), user, source="Spitzer et al. (2006)", license=GAD7["license"])


def _instrument(db: Session, instrument_id: int, user: models.User) -> models.Instrument:
    inst = db.get(models.Instrument, instrument_id)
    if not inst:
        raise HTTPException(404, "Instrument not found")
    get_project_or_404(db, inst.project_id, user)
    return inst


@router.get("/instruments/{instrument_id}", response_model=schemas.InstrumentOut)
def get_instrument(instrument_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return _inst_out(_instrument(db, instrument_id, user))


@router.get("/instruments/{instrument_id}/items", response_model=list[schemas.ItemOut])
def get_items(instrument_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user)):
    return _instrument(db, instrument_id, user).items


@router.delete("/instruments/{instrument_id}", status_code=204)
def delete_instrument(instrument_id: int, db: Session = Depends(get_db),
                      user: models.User = Depends(get_current_user)):
    inst = _instrument(db, instrument_id, user)
    if user.role != models.Role.ADMIN and inst.project.owner_id != user.id:
        raise HTTPException(403, "Only the project owner can delete instruments")
    audit(db, user, "delete", "instrument", inst.id, inst.project_id, name=inst.name)
    db.delete(inst)
    db.commit()
    return Response(status_code=204)


@router.post("/instruments/{instrument_id}/translate-options", response_model=schemas.InstrumentOut)
def translate_options(instrument_id: int, db: Session = Depends(get_db),
                      user: models.User = Depends(get_current_user), ai: AIServices = Depends(ai_dep)):
    inst = _instrument(db, instrument_id, user)
    if inst.items and all(it.response_type == "Statement set" for it in inst.items):
        raise HTTPException(422, "This instrument uses graded statements per item; they are adapted with each item, "
                                 "not as a shared response scale")
    options = inst.response_options or list(DEFAULT_RESPONSE_OPTIONS)
    inst.translated_response_options = ai.translate_options(options, inst.project.target_language,
                                                         inst.project.source_language)
    audit(db, user, "translate_options", "instrument", inst.id, inst.project_id, provider=ai.provider.model_version)
    db.commit()
    db.refresh(inst)
    return _inst_out(inst)
