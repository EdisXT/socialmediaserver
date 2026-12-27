import logging

from fastapi import APIRouter, BackgroundTasks, Depends, status, HTTPException
from fastapi.security.oauth2 import OAuth2PasswordRequestForm
from .. import database, schemas, models, utils, oauth2, email_utils
from sqlalchemy.exc import OperationalError, TimeoutError
from sqlalchemy.orm import Session

router = APIRouter(tags=['Authentication'])

@router.post('/login', response_model=schemas.Token)
def login(user_credentials : OAuth2PasswordRequestForm = Depends(), db : Session = Depends(database.get_db)):
    if ("\0" in user_credentials.username or "\0" in user_credentials.password
            or len(user_credentials.password) > 4096):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Invalid Credentials")
    try:
        user = db.query(models.User).filter(models.User.email == user_credentials.username).first()
    except (OperationalError, TimeoutError):
        # A handled response passes through the configured CORS middleware.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Sign-in is temporarily unavailable. Please try again later.",
        ) from None

    if not user:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                             detail="Invalid Credentials")
    if not utils.verify(user_credentials.password, user.password):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                             detail=f"Invalid Credentials")

    if not user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please verify your email before logging in"
    )
    #create a token
    #return token
    access_token = oauth2.create_access_token(data= {"user_id": user.id})
    return {"access_token": access_token, "token_type": "bearer"}


def deliver_email(send, address, token):
    try:
        send(address, token)
    except Exception:
        # Provider exceptions may contain the recipient or the full email.
        raise HTTPException(503, "Email delivery unavailable. Try again later.") from None


@router.post('/resend-verification')
def resend_verification(
    request: schemas.ForgotPassword,
    db: Session = Depends(database.get_db)
):
    user = db.query(models.User).filter(
        models.User.email == request.email
    ).first()

    if not user:
        return {
            "message": "If an unverified account with that email exists, a verification email has been sent"
        }

    if user.is_verified:
        return {
            "message": "This email is already verified. You can log in."
        }

    verification_token = oauth2.create_email_verification_token(
        user.id
    )

    deliver_email(email_utils.send_verification_email, user.email, verification_token)

    return {
        "message": "Verification email sent. Check your inbox."
    }

def _send_reset_link(email: str, token: str) -> None:
    try:
        email_utils.send_password_reset_email(email, token)
    except Exception:
        # The response is intentionally identical for known and unknown addresses.
        logging.getLogger(__name__).warning("Reset email delivery failed")


@router.post('/forgot-password')
def forgot_password(
    request: schemas.ForgotPassword,
    background_tasks: BackgroundTasks,
    db: Session = Depends(database.get_db)
):
    user = db.query(models.User).filter(models.User.email == request.email).first()
    if user:
        token = oauth2.create_password_reset_token(user.id, user.password)
        background_tasks.add_task(_send_reset_link, user.email, token)
    return {"message": "If an account with that email exists, a password reset link has been sent"}


@router.post('/reset-password')
def reset_password(
    request: schemas.ResetPassword,
    db: Session = Depends(database.get_db)
):
    invalid = HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired password reset token")
    claims = oauth2.verify_password_reset_token(request.token)
    if not claims:
        raise invalid

    user_id, state = claims
    # Only one request may consume a link, even on different API workers.
    user = db.query(models.User).filter_by(id=user_id).with_for_update().first()
    if user is None or not oauth2.matches_password_state(state, user.password):
        raise invalid

    user.password = utils.hash(request.new_password)
    db.commit()
    return {"message": "Password reset successfully"}
