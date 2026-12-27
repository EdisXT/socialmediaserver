import hmac

from jose import JWTError, jwt
from datetime import datetime, timedelta, timezone
from time import time
from . import schemas, database, models
from fastapi import Depends, status, HTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from .config import settings

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login") #endpoint of our login endpoint

#SECRET KEY
#Algorithm
#Expiration time

SECRET_KEY = settings.secret_key 
ALGORITHM = settings.algorithm
ACCESS_TOKEN_EXPIRE_MINUTES = settings.access_token_expire_minutes
EMAIL_VERIFICATION_EXPIRE_MINUTES = 30
PASSWORD_RESET_EXPIRE_MINUTES = 15

def create_access_token(data: dict) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {**data, "type": "access", "exp": expire}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def create_email_verification_token(user_id: int):
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=EMAIL_VERIFICATION_EXPIRE_MINUTES
    )

    payload = {
        "user_id": user_id,
        "type": "email_verification",
        "exp": expire
    }

    token = jwt.encode(
        payload,
        SECRET_KEY,
        algorithm=ALGORITHM
    )

    return token

def _password_state(password_hash: str) -> str:
    # Bind links to the current bcrypt hash without putting that hash in a JWT.
    return hmac.digest(SECRET_KEY.encode(), b"reset-v1:" + password_hash.encode(), "sha256").hex()


def create_password_reset_token(user_id: int, password_hash: str) -> str:
    return jwt.encode({
        "user_id": user_id,
        "type": "password_reset",
        "state": _password_state(password_hash),
        "exp": datetime.now(timezone.utc) + timedelta(minutes=PASSWORD_RESET_EXPIRE_MINUTES),
    }, SECRET_KEY, algorithm=ALGORITHM)


def matches_password_state(state: str, password_hash: str) -> bool:
    return hmac.compare_digest(state.encode(), _password_state(password_hash).encode())


def _claims(token: str, purpose: str) -> dict | None:
    try:
        payload = jwt.decode(
            token, SECRET_KEY, algorithms=[ALGORITHM], options={"require_exp": True}
        )
    except (JWTError, TypeError, ValueError, OverflowError, RecursionError):
        return None

    # Only old access tokens had exactly these two claims and no purpose.
    legacy = purpose == "access" and set(payload) == {"user_id", "exp"}
    if not legacy and payload.get("type") != purpose:
        return None
    user_id = payload.get("user_id")
    if type(user_id) is not int or not 1 <= user_id <= 2**31 - 1:
        return None
    expiry = payload["exp"]
    if type(expiry) is not int or expiry <= time():
        return None
    return payload


def verify_password_reset_token(token: str) -> tuple[int, str] | None:
    claims = _claims(token, "password_reset")
    if not claims or not isinstance(claims.get("state"), str):
        return None
    return claims["user_id"], claims["state"]


def verify_email_verification_token(token: str) -> int | None:
    claims = _claims(token, "email_verification")
    return claims["user_id"] if claims else None


def access_claims(token: str, credentials_exception: HTTPException) -> tuple[int, int]:
    claims = _claims(token, "access")
    if claims is None:
        raise credentials_exception
    return claims["user_id"], claims["exp"]


def verify_access_token(token: str, credentials_exception: HTTPException) -> schemas.TokenData:
    user_id, _ = access_claims(token, credentials_exception)
    return schemas.TokenData(id=user_id)


def get_current_user(
    token: str = Depends(oauth2_scheme), db: Session = Depends(database.get_db)
) -> models.User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    claims = verify_access_token(token, credentials_exception)
    user = db.get(models.User, claims.id)
    if user is None:
        raise credentials_exception
    return user
