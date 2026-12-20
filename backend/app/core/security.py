from datetime import UTC, datetime, timedelta
from uuid import UUID

import bcrypt
import jwt
from fastapi import HTTPException

from app.core.config import signing_key

ISSUER = "ai-red-team-arena"
AUDIENCE = "arena-api"


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12)).decode()


def verify_password(password: str, digest: str) -> bool:
    return bcrypt.checkpw(password.encode(), digest.encode())


def issue_token(user_id: UUID, session_id: UUID, expires: datetime) -> str:
    now = datetime.now(UTC)
    return jwt.encode({"iss": ISSUER, "aud": AUDIENCE, "sub": str(user_id), "jti": str(session_id),
                       "iat": now, "exp": expires}, signing_key(), algorithm="HS256")


def unauthorized():
    return HTTPException(401, "Invalid credentials or expired session", headers={"WWW-Authenticate": "Bearer"})


def read_token(token: str) -> tuple[UUID, UUID]:
    try:
        claims = jwt.decode(token, signing_key(), algorithms=["HS256"], audience=AUDIENCE, issuer=ISSUER,
                            options={"require": ["iss", "aud", "sub", "jti", "iat", "exp"]})
        return UUID(claims["sub"]), UUID(claims["jti"])
    except (jwt.InvalidTokenError, ValueError, TypeError, AttributeError):
        raise unauthorized() from None


SESSION_LIFETIME = timedelta(minutes=30)
