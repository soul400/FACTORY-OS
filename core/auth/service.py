"""Operator authentication; credentials and sessions never stored in plaintext."""
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets

from sqlalchemy import select, text
from sqlalchemy.orm import Session
from infrastructure.database.models import User, UserSession

ITERATIONS = 600_000
SESSION_HOURS = 12
OPERATOR_ROLES = frozenset({"owner", "operator"})


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        # Similar work for unknown accounts.
        hashlib.pbkdf2_hmac("sha256", password.encode(), bytes(16), ITERATIONS)
        return False
    try:
        scheme, rounds, salt, expected = stored.split("$")
        if scheme != "pbkdf2_sha256" or int(rounds) != ITERATIONS:
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS)
        return hmac.compare_digest(digest, bytes.fromhex(expected))
    except (ValueError, TypeError):
        return False


def bootstrap(db: Session, username: str, password: str) -> User:
    # Serialize first-user creation across concurrent API processes.
    db.execute(text("SELECT pg_advisory_xact_lock(672563018)"))
    if db.query(User).count():
        raise ValueError("Operator already configured")
    user = User(username=username, display_name=username, role="owner", password_hash=hash_password(password))
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def login(db: Session, username: str, password: str) -> tuple[User, str] | None:
    user = db.execute(select(User).where(User.username == username).with_for_update()).scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if not user:
        verify_password(password, None)
        return None
    if user.locked_until and user.locked_until > now:
        return None
    if user.locked_until:
        user.failed_login_attempts = 0
        user.locked_until = None
    if not user.is_active or not verify_password(password, user.password_hash):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= 5:
            user.locked_until = now + timedelta(minutes=15)
        db.commit()
        return None
    if user.role not in OPERATOR_ROLES:
        return None
    user.failed_login_attempts = 0
    user.locked_until = None
    token = secrets.token_urlsafe(32)
    db.add(UserSession(token_hash=token_digest(token), user_id=user.id,
                       expires_at=now + timedelta(hours=SESSION_HOURS)))
    db.commit()
    return user, token


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def authenticate(db: Session, token: str | None) -> User | None:
    if not token:
        return None
    return db.execute(select(User).join(UserSession, UserSession.user_id == User.id).where(
        UserSession.token_hash == token_digest(token),
        UserSession.expires_at > datetime.now(timezone.utc), User.is_active.is_(True),
    )).scalar_one_or_none()
