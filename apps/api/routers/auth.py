from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from apps.api import models, schemas
from apps.api.config import get_settings
from apps.api.database import get_db
from apps.api.security import create_access_token, get_current_user, hash_password, require_roles, verify_password
from apps.api.services import audit

router = APIRouter(prefix="/api", tags=["auth"])


def _token(user: models.User) -> dict:
    return {"access_token": create_access_token(user), "token_type": "bearer", "user": user}


@router.post("/auth/register", response_model=schemas.TokenResponse, status_code=201)
def register(body: schemas.RegisterRequest, db: Session = Depends(get_db)):
    user_count = db.scalar(select(func.count(models.User.id)))
    if user_count and not get_settings().allow_registration:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Self-registration is disabled; ask an administrator")
    email = body.email.lower()
    if db.scalar(select(models.User).where(models.User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    # The first account becomes the administrator; everyone else starts as a researcher.
    role = models.Role.ADMIN if not user_count else models.Role.RESEARCHER
    user = models.User(email=email, full_name=body.full_name.strip(), hashed_password=hash_password(body.password),
                       role=role, organization=body.organization)
    db.add(user)
    db.flush()
    audit(db, user, "register", "user", user.id, role=role)
    db.commit()
    db.refresh(user)
    return _token(user)


def _authenticate(db: Session, email: str, password: str) -> models.User:
    user = db.scalar(select(models.User).where(models.User.email == email.lower()))
    if not user or not verify_password(password, user.hashed_password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account is disabled")
    return user


@router.post("/auth/login", response_model=schemas.TokenResponse)
def login(body: schemas.LoginRequest, db: Session = Depends(get_db)):
    return _token(_authenticate(db, body.email, body.password))


@router.post("/auth/token", include_in_schema=True, summary="OAuth2 password flow (used by Swagger UI)")
def token(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = _authenticate(db, form.username, form.password)
    return {"access_token": create_access_token(user), "token_type": "bearer"}


@router.get("/auth/me", response_model=schemas.UserOut)
def me(user: models.User = Depends(get_current_user)):
    return user


@router.get("/users", response_model=List[schemas.UserOut])
def list_users(db: Session = Depends(get_db), _: models.User = Depends(require_roles(models.Role.ADMIN))):
    return db.scalars(select(models.User).order_by(models.User.id)).all()


@router.patch("/users/{user_id}", response_model=schemas.UserOut)
def update_user(user_id: int, body: schemas.UserUpdate, db: Session = Depends(get_db),
                admin: models.User = Depends(require_roles(models.Role.ADMIN))):
    user = db.get(models.User, user_id)
    if not user:
        raise HTTPException(404, "User not found")
    if user.id == admin.id and (body.role not in (None, models.Role.ADMIN) or body.is_active is False):
        raise HTTPException(400, "You cannot demote or disable your own account")
    changes = body.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(user, k, v)
    audit(db, admin, "update_user", "user", user.id, **changes)
    db.commit()
    db.refresh(user)
    return user
