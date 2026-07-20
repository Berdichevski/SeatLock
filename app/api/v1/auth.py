from datetime import UTC, datetime

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_user
from app.core.config import settings
from app.core.exceptions import AuthenticationError, ConflictError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    token_digest,
    verify_password,
)
from app.db.models.entities import RefreshToken, User
from app.db.session import get_session
from app.schemas.auth import (
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    TokenPair,
    UserRead,
    UserUpdate,
)
from app.services.email_service import enqueue_welcome_email

router = APIRouter(tags=["authentication"])


def _pair(user: User) -> tuple[TokenPair, RefreshToken]:
    access_token = create_access_token(user.id)
    refresh_token = create_refresh_token(user.id)
    payload = decode_token(refresh_token, "refresh")
    record = RefreshToken(
        user_id=user.id,
        jti=payload["jti"],
        token_hash=token_digest(refresh_token),
        expires_at=datetime.fromtimestamp(payload["exp"], tz=UTC),
    )
    return (
        TokenPair(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=settings.access_token_minutes * 60,
        ),
        record,
    )


@router.post("/auth/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def register(request: RegisterRequest, session: AsyncSession = Depends(get_session)) -> User:
    email = request.email.lower()
    result = await session.execute(select(User.id).where(User.email == email))
    if result.scalar_one_or_none() is not None:
        raise ConflictError("EMAIL_ALREADY_REGISTERED", "Email is already registered")
    user = User(
        email=email,
        password_hash=hash_password(request.password),
        first_name=request.first_name,
        last_name=request.last_name,
        role=request.role,
    )
    session.add(user)
    enqueue_welcome_email(session, user)
    await session.commit()
    await session.refresh(user)
    return user


@router.post("/auth/login", response_model=TokenPair)
async def login(request: LoginRequest, session: AsyncSession = Depends(get_session)) -> TokenPair:
    result = await session.execute(select(User).where(User.email == request.email.lower()))
    user = result.scalar_one_or_none()
    if user is None or not verify_password(request.password, user.password_hash):
        raise AuthenticationError("Invalid email or password")
    if not user.is_active:
        raise AuthenticationError("User account is inactive")
    pair, record = _pair(user)
    session.add(record)
    await session.commit()
    return pair


@router.post("/auth/refresh", response_model=TokenPair)
async def refresh(
    request: RefreshRequest, session: AsyncSession = Depends(get_session)
) -> TokenPair:
    payload = decode_token(request.refresh_token, "refresh")
    result = await session.execute(
        select(RefreshToken).where(
            RefreshToken.jti == payload["jti"],
            RefreshToken.token_hash == token_digest(request.refresh_token),
        )
    )
    old_record = result.scalar_one_or_none()
    if old_record is None or old_record.revoked_at is not None:
        raise AuthenticationError("Refresh token is revoked")
    user = await session.get(User, old_record.user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("User account is inactive")
    old_record.revoked_at = datetime.now(UTC)
    pair, new_record = _pair(user)
    session.add(new_record)
    await session.commit()
    return pair


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: LogoutRequest, session: AsyncSession = Depends(get_session)) -> None:
    payload = decode_token(request.refresh_token, "refresh")
    result = await session.execute(
        select(RefreshToken).where(
            RefreshToken.jti == payload["jti"],
            RefreshToken.token_hash == token_digest(request.refresh_token),
        )
    )
    record = result.scalar_one_or_none()
    if record and record.revoked_at is None:
        record.revoked_at = datetime.now(UTC)
        await session.commit()


@router.get("/users/me", response_model=UserRead)
async def get_me(user: User = Depends(get_current_user)) -> User:
    return user


@router.patch("/users/me", response_model=UserRead)
async def update_me(
    request: UserUpdate,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> User:
    for field, value in request.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    await session.commit()
    await session.refresh(user)
    return user
