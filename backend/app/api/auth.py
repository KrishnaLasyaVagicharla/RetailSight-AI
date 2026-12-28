from collections import defaultdict
from datetime import datetime, timedelta, timezone
import hashlib
import secrets
import time
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.database.config import settings
from app.database.session import get_db
from app.models.models import PasswordResetToken, User
from app.schemas.schemas import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserLogin,
    UserOut,
    UserRegister,
)
from app.utils.email_service import is_smtp_configured, send_password_reset_email
from app.services.activity_service import record_successful_login
from app.utils.security import create_access_token, hash_password, validate_password_strength, verify_password

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

# Lightweight in-memory sliding-window rate limiter for password reset requests
_RESET_RATE_WINDOW_SEC = 15 * 60
_RESET_RATE_MAX = 3
_reset_ip_hits: dict[str, list[float]] = defaultdict(list)
_reset_email_hits: dict[str, list[float]] = defaultdict(list)


def _check_reset_rate_limit(key_ip: str, key_email: str) -> None:
    now = time.monotonic()
    cutoff = now - _RESET_RATE_WINDOW_SEC
    _reset_ip_hits[key_ip] = [t for t in _reset_ip_hits[key_ip] if t > cutoff]
    _reset_email_hits[key_email] = [t for t in _reset_email_hits[key_email] if t > cutoff]
    if len(_reset_ip_hits[key_ip]) >= _RESET_RATE_MAX or len(_reset_email_hits[key_email]) >= _RESET_RATE_MAX:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many password reset requests. Please wait a few minutes before trying again.",
        )
    _reset_ip_hits[key_ip].append(now)
    _reset_email_hits[key_email].append(now)


def _hash_reset_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


@router.get("/setup-status")
def setup_status(db: Session = Depends(get_db)):
    user_count = db.query(User).count()
    admin_count = db.query(User).filter(User.role == "admin").count()
    return {
        "needs_setup": admin_count == 0,
        "user_count": user_count,
    }


@router.get("/password-reset-status")
def password_reset_status():
    return {
        "email_configured": is_smtp_configured(),
        "expires_minutes": settings.PASSWORD_RESET_EXPIRE_MINUTES,
    }


@router.post("/forgot-password")
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Secure password reset request.

    - Never reveals whether an email is registered.
    - Never logs or returns raw reset tokens.
    - Clearly reports when SMTP email delivery is not configured.
    """
    email = payload.email.lower().strip()
    client_ip = request.client.host if request.client else "unknown"
    _check_reset_rate_limit(client_ip, email)

    if not is_smtp_configured():
        return {
            "email_configured": False,
            "message": (
                "Email delivery (SMTP) is not currently configured on the server, so no reset email or OTP was sent. "
                "Configure SMTP settings in backend/.env or contact your store administrator."
            ),
        }

    generic_msg = "If an account is registered for that email address, a password reset link has been sent."
    user = db.query(User).filter(User.email == email, User.is_active == True).first()
    if user:
        now = datetime.now(timezone.utc)
        # Invalidate any prior unused reset tokens for this user
        db.query(PasswordResetToken).filter(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at == None,
        ).update({"used_at": now}, synchronize_session=False)

        raw_token = secrets.token_urlsafe(32)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=_hash_reset_token(raw_token),
                expires_at=now + timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES),
                request_ip=client_ip[:64],
            )
        )
        db.commit()

        # Email delivery (raw token is never logged or returned in API response)
        send_password_reset_email(user.email, raw_token)

    return {"email_configured": True, "message": generic_msg}


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    if payload.new_password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="New password and confirm password do not match.")

    token_hash = _hash_reset_token(payload.token.strip())
    rec = db.query(PasswordResetToken).filter(PasswordResetToken.token_hash == token_hash).first()
    if not rec or rec.used_at is not None:
        raise HTTPException(status_code=400, detail="Invalid or already used password reset token.")

    now = datetime.now(timezone.utc)
    expires_at = rec.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < now:
        rec.used_at = now
        db.commit()
        raise HTTPException(status_code=400, detail="This password reset token has expired. Please request a new one.")

    user = db.query(User).filter(User.id == rec.user_id, User.is_active == True).first()
    if not user:
        raise HTTPException(status_code=400, detail="Invalid password reset token.")

    user.password_hash = hash_password(payload.new_password)
    user.token_version = int(user.token_version or 0) + 1
    # Invalidate this token and any other unused tokens for the user
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.used_at == None,
    ).update({"used_at": now}, synchronize_session=False)
    db.commit()

    return {"status": "ok", "message": "Your password has been reset successfully. You can now sign in."}


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Allow an authenticated Admin or Employee to securely change their own password.

    Invalidates all previously issued JWT access tokens by incrementing `token_version`.
    """
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )

    if payload.new_password != payload.confirm_new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password and confirm new password do not match.",
        )

    strength_error = validate_password_strength(payload.new_password)
    if strength_error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=strength_error,
        )

    if verify_password(payload.new_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from your current password.",
        )

    now = datetime.now(timezone.utc)
    current_user.password_hash = hash_password(payload.new_password)
    current_user.token_version = int(current_user.token_version or 0) + 1

    # Also invalidate any unused password reset tokens
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == current_user.id,
        PasswordResetToken.used_at == None,
    ).update({"used_at": now}, synchronize_session=False)

    db.commit()

    return {
        "status": "ok",
        "message": "Password changed successfully. Please sign in again with your new password.",
    }


@router.post("/setup-admin", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def setup_first_admin(payload: UserRegister, db: Session = Depends(get_db)):
    if db.query(User).filter(User.role == "admin").count() > 0:
        raise HTTPException(status_code=400, detail="Administrator already exists. Please sign in instead.")
    if db.query(User).filter(User.email == payload.email.lower()).first():
        raise HTTPException(status_code=400, detail="Email is already registered.")
    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role="admin",
        preferred_language=payload.preferred_language or "en",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    record_successful_login(db, user)
    token = create_access_token(user.id, user.role, token_version=user.token_version)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegister, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="An account with this email already exists.")
    # Public self-registration creates employee accounts; first user if none exists becomes admin.
    role = "admin" if db.query(User).count() == 0 else "employee"
    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=role,
        store_id=payload.store_id,
        preferred_language=payload.preferred_language or "en",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    record_successful_login(db, user)
    token = create_access_token(user.id, user.role, token_version=user.token_version)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenResponse)
def login(payload: UserLogin, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Your account has been deactivated.")
    record_successful_login(db, user)
    token = create_access_token(user.id, user.role, token_version=user.token_version)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return UserOut.model_validate(current_user)
