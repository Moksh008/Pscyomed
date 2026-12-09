from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from apps.api import models, schemas
from apps.api.database import get_db
from apps.api.security import get_current_user, require_roles
from apps.api.services import AIServices, audit, ai_dep, knowledge_doc_dict

router = APIRouter(prefix="/api/knowledge", tags=["knowledge base"])


@router.get("/search")
def search(q: str = Query(..., min_length=1, max_length=500), language: Optional[str] = None,
           population: Optional[str] = None, source_type: Optional[str] = None,
           top_k: int = Query(8, ge=1, le=50), _: models.User = Depends(get_current_user),
           ai: AIServices = Depends(ai_dep)):
    return ai.kb.search(q, target_language=language, target_population=population, source_type=source_type,
                        top_k=top_k)


@router.get("/documents")
def list_documents(_: models.User = Depends(get_current_user), ai: AIServices = Depends(ai_dep)):
    return ai.kb.corpus


@router.post("/documents", status_code=201)
def add_document(body: schemas.KnowledgeDocIn, db: Session = Depends(get_db),
                 user: models.User = Depends(require_roles(*models.Role.REVIEWERS)),
                 ai: AIServices = Depends(ai_dep)):
    doc = models.KnowledgeDocument(**body.model_dump(), created_by=user.id)
    db.add(doc)
    db.flush()
    audit(db, user, "create", "knowledge_document", doc.id, title=doc.title)
    db.commit()
    db.refresh(doc)
    ai.sync_knowledge(db)
    return knowledge_doc_dict(doc)


@router.delete("/documents/{doc_id}", status_code=204)
def delete_document(doc_id: int, db: Session = Depends(get_db), user: models.User = Depends(get_current_user),
                    ai: AIServices = Depends(ai_dep)):
    doc = db.get(models.KnowledgeDocument, doc_id)
    if not doc:
        raise HTTPException(404, "Document not found (bundled corpus documents cannot be deleted)")
    if user.role != models.Role.ADMIN and doc.created_by != user.id:
        raise HTTPException(403, "Only the contributor or an admin can delete this document")
    audit(db, user, "delete", "knowledge_document", doc.id, title=doc.title)
    db.delete(doc)
    db.commit()
    ai.sync_knowledge(db)
    return Response(status_code=204)
