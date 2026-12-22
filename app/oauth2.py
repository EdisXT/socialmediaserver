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

def create_password_reset_token(user_id: int):
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=PASSWORD_RESET_EXPIRE_MINUTES
    )

    payload = {
        "user_id": user_id,
        "type": "password_reset",
        "exp": expire
    }

    token = jwt.encode(
        payload,
        SECRET_KEY,
        algorithm=ALGORITHM
    )

    return token

def verify_password_reset_token(token: str):
    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )

        user_id = payload.get("user_id")
        token_type = payload.get("type")

        if user_id is None or token_type != "password_reset":
            return None

        return user_id

    except JWTError:
        return None

def verify_email_verification_token(token: str):
    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )

        user_id = payload.get("user_id")
        token_type = payload.get("type")

        if user_id is None or token_type != "email_verification":
            return None

        return user_id

    except JWTError:
        return None


def access_claims(token: str, credentials_exception: HTTPException) -> tuple[int, int]:
    try:
        payload = jwt.decode(
            token, SECRET_KEY, algorithms=[ALGORITHM], options={"require_exp": True}
        )
    except (JWTError, TypeError, ValueError, OverflowError):
        # Malformed time claims can raise conversion errors in python-jose.
        raise credentials_exception from None

    # Legacy logins issued only user_id and exp. Explicit null is not legacy.
    if "type" not in payload:
        if set(payload) != {"user_id", "exp"}:
            raise credentials_exception
    elif payload["type"] != "access":
        raise credentials_exception

    user_id = payload.get("user_id")
    if type(user_id) is not int or not 1 <= user_id <= 2**31 - 1:
        raise credentials_exception
    if type(payload["exp"]) is not int or payload["exp"] <= time():
        raise credentials_exception
    return user_id, payload["exp"]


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
