import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import require_roles
from app.core.exceptions import ConflictError, NotFoundError
from app.db.models.entities import (
    AuditLog,
    Event,
    Order,
    Refund,
    RefundStatus,
    User,
    UserRole,
)
from app.db.session import get_session
from app.schemas.auth import UserAdminUpdate, UserRead
from app.schemas.commerce import OrderRead, RefundRead
from app.schemas.common import AuditLogRead
from app.schemas.resources import EventRead
from app.services.order_service import order_to_schema

router = APIRouter(tags=["management"])
organizer_dependency = require_roles(UserRole.ORGANIZER, UserRole.ADMIN)
admin_dependency = require_roles(UserRole.ADMIN)


@router.get("/organizer/events", response_model=list[EventRead])
async def organizer_events(
    user: User = Depends(organizer_dependency),
    session: AsyncSession = Depends(get_session),
) -> list[Event]:
    query = select(Event).order_by(Event.starts_at.desc())
    if user.role is not UserRole.ADMIN:
        query = query.where(Event.organizer_id == user.id)
    return list((await session.execute(query)).scalars())


@router.get("/organizer/orders", response_model=list[OrderRead])
async def organizer_orders(
    event_id: int | None = None,
    user: User = Depends(organizer_dependency),
    session: AsyncSession = Depends(get_session),
) -> list[OrderRead]:
    query = select(Order).join(Event, Event.id == Order.event_id)
    if user.role is not UserRole.ADMIN:
        query = query.where(Event.organizer_id == user.id)
    if event_id is not None:
        query = query.where(Order.event_id == event_id)
    query = query.order_by(Order.created_at.desc()).limit(500)
    orders = list((await session.execute(query)).scalars())
    return [await order_to_schema(session, order) for order in orders]


@router.get("/organizer/refunds", response_model=list[RefundRead])
async def organizer_refunds(
    refund_status: RefundStatus | None = Query(default=None, alias="status"),
    user: User = Depends(organizer_dependency),
    session: AsyncSession = Depends(get_session),
) -> list[Refund]:
    query = (
        select(Refund)
        .join(Order, Order.id == Refund.order_id)
        .join(Event, Event.id == Order.event_id)
    )
    if user.role is not UserRole.ADMIN:
        query = query.where(Event.organizer_id == user.id)
    if refund_status is not None:
        query = query.where(Refund.status == refund_status)
    query = query.order_by(Refund.created_at.desc()).limit(500)
    return list((await session.execute(query)).scalars())


@router.get("/admin/users", response_model=list[UserRead])
async def admin_users(
    search: str | None = None,
    role: UserRole | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    _: User = Depends(admin_dependency),
    session: AsyncSession = Depends(get_session),
) -> list[User]:
    query = select(User)
    if search:
        query = query.where(User.email.ilike(f"%{search.strip()}%"))
    if role is not None:
        query = query.where(User.role == role)
    query = (
        query.order_by(User.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return list((await session.execute(query)).scalars())


@router.patch("/admin/users/{user_id}", response_model=UserRead)
async def admin_update_user(
    user_id: uuid.UUID,
    request: UserAdminUpdate,
    admin: User = Depends(admin_dependency),
    session: AsyncSession = Depends(get_session),
) -> User:
    target = await session.get(User, user_id)
    if target is None:
        raise NotFoundError("USER_NOT_FOUND", "User not found")
    changes = request.model_dump(exclude_unset=True)
    if target.id == admin.id and (
        changes.get("is_active") is False or changes.get("role") not in (None, UserRole.ADMIN)
    ):
        raise ConflictError("ADMIN_SELF_LOCKOUT", "Admin cannot remove their own access")
    for field, value in changes.items():
        setattr(target, field, value)
    await session.commit()
    await session.refresh(target)
    return target


@router.get("/admin/audit-logs", response_model=list[AuditLogRead])
async def admin_audit_logs(
    action: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=100, ge=1, le=500),
    _: User = Depends(admin_dependency),
    session: AsyncSession = Depends(get_session),
) -> list[AuditLog]:
    query = select(AuditLog)
    if action:
        query = query.where(AuditLog.action.ilike(f"%{action.strip()}%"))
    query = (
        query.order_by(AuditLog.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return list((await session.execute(query)).scalars())
