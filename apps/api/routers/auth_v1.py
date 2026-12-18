"""Local operator session endpoints."""
import hmac
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from core.auth.service import authenticate, bootstrap, login, token_digest, SESSION_HOURS
from core.config import get_settings
from infrastructure.database.models import User, UserSession
from infrastructure.database.session import get_db

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
COOKIE = "factory_session"

class LoginPayload(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=256)

class BootstrapPayload(LoginPayload):
    password: str = Field(min_length=12, max_length=256)
    bootstrap_secret: str = Field(min_length=1, max_length=512)

def get_request_token(request: Request) -> str | None:
    authorization = request.headers.get("Authorization", "")
    if authorization.startswith("Bearer "):
        return authorization[7:]
    return request.cookies.get(COOKIE)

@router.get("/status")
def status(db: Session = Depends(get_db)):
    return {"configured": db.query(User).count() > 0}

@router.post("/bootstrap", status_code=201)
def bootstrap_endpoint(payload: BootstrapPayload, db: Session = Depends(get_db)):
    secret = get_settings().bootstrap_secret
    if len(secret) < 32 or not hmac.compare_digest(secret.encode(), payload.bootstrap_secret.encode()):
        raise HTTPException(403, "Bootstrap denied")
    try:
        user = bootstrap(db, payload.username, payload.password)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"id": user.id, "username": user.username}

@router.post("/login")
def login_endpoint(payload: LoginPayload, response: Response, db: Session = Depends(get_db)):
    entry = login(db, payload.username, payload.password)
    if not entry:
        raise HTTPException(401, "Invalid credentials or temporarily locked")
    user, token = entry
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict",
                        secure=get_settings().session_cookie_secure, max_age=SESSION_HOURS * 3600)
    return {"id": user.id, "username": user.username, "role": user.role}

@router.get("/me")
def me(request: Request, db: Session = Depends(get_db)):
    user = authenticate(db, get_request_token(request))
    if not user:
        raise HTTPException(401, "Authentication required")
    return {"id": user.id, "username": user.username, "role": user.role}

@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = get_request_token(request)
    if token:
        db.query(UserSession).filter(UserSession.token_hash == token_digest(token)).delete()
        db.commit()
    response.delete_cookie(COOKIE)
    return {"ok": True}
