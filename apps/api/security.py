"""Authentication (bcrypt + JWT) and authorization (roles + project membership)."""
import datetime as dt
from typing import Callable, Optional

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from apps.api import models
from apps.api.config import get_settings
from apps.api.database import get_db

ALGORITHM = "HS256"
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/token", auto_error=False)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8")[:72], bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8")[:72], hashed.encode())
    except ValueError:
        return False


def create_access_token(user: models.User) -> str:
    s = get_settings()
    now = dt.datetime.now(dt.timezone.utc)
    payload = {"sub": str(user.id), "role": user.role, "iat": now,
               "exp": now + dt.timedelta(minutes=s.access_token_expire_minutes)}
    return jwt.encode(payload, s.secret_key, algorithm=ALGORITHM)


def get_current_user(token: Optional[str] = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> models.User:
    unauthorized = HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated",
                                 headers={"WWW-Authenticate": "Bearer"})
    if not token:
        raise unauthorized
    try:
        payload = jwt.decode(token, get_settings().secret_key, algorithms=[ALGORITHM])
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise unauthorized
    user = db.get(models.User, user_id)
    if not user or not user.is_active:
        raise unauthorized
    return user


def require_roles(*roles: str) -> Callable:
    def dep(user: models.User = Depends(get_current_user)) -> models.User:
        if user.role not in roles and user.role != models.Role.ADMIN:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Requires role: {', '.join(roles)}")
        return user
    return dep


def can_access_project(user: models.User, project: models.Project) -> bool:
    if user.role == models.Role.ADMIN or project.owner_id == user.id:
        return True
    return any(m.user_id == user.id for m in project.members)


def get_project_or_404(db: Session, project_id: int, user: models.User) -> models.Project:
    project = db.get(models.Project, project_id)
    if not project or not can_access_project(user, project):
        # 404 (not 403) avoids leaking the existence of other teams' projects
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    return project


def assert_can_manage(user: models.User, project: models.Project) -> None:
    if user.role != models.Role.ADMIN and project.owner_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the project owner can do this")
