from email.message import EmailMessage
from email.utils import formataddr
from typing import Any

import aiosmtplib
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.models.entities import EmailOutbox, Event, Order, Refund, User


def enqueue_email(
    session: AsyncSession,
    *,
    recipient: str,
    subject: str,
    body_text: str,
    template: str,
    payload: dict[str, Any] | None = None,
) -> EmailOutbox:
    message = EmailOutbox(
        recipient=recipient.lower(),
        subject=subject,
        body_text=body_text,
        template=template,
        payload=payload,
        max_attempts=settings.email_max_attempts,
    )
    session.add(message)
    return message


def enqueue_welcome_email(session: AsyncSession, user: User) -> EmailOutbox:
    return enqueue_email(
        session,
        recipient=user.email,
        subject="Добро пожаловать в SeatLock",
        template="welcome",
        body_text=(
            f"Здравствуйте, {user.first_name}!\n\n"
            "Ваш аккаунт SeatLock создан. Теперь вы можете бронировать места и "
            "получать электронные билеты.\n\n"
            f"Открыть SeatLock: {settings.frontend_base_url}\n"
        ),
        payload={"user_id": str(user.id)},
    )


def enqueue_purchase_email(
    session: AsyncSession,
    *,
    user: User,
    order: Order,
    event: Event,
    ticket_numbers: list[str],
) -> EmailOutbox:
    tickets = "\n".join(f"- {number}" for number in ticket_numbers)
    return enqueue_email(
        session,
        recipient=user.email,
        subject=f"Билеты на «{event.title}» оплачены",
        template="purchase_confirmation",
        body_text=(
            f"Здравствуйте, {user.first_name}!\n\n"
            f"Заказ {order.id} успешно оплачен.\n"
            f"Мероприятие: {event.title}\n"
            f"Сумма: {order.total_amount} {order.currency}\n"
            f"Билеты:\n{tickets}\n\n"
            f"Заказы и билеты: {settings.frontend_base_url}/orders/{order.id}\n"
        ),
        payload={
            "user_id": str(user.id),
            "order_id": str(order.id),
            "event_id": event.id,
            "ticket_numbers": ticket_numbers,
        },
    )


def enqueue_refund_email(
    session: AsyncSession,
    *,
    user: User,
    order: Order,
    event: Event,
    refund: Refund,
) -> EmailOutbox:
    return enqueue_email(
        session,
        recipient=user.email,
        subject=f"Возврат по заказу {order.id} выполнен",
        template="refund_confirmation",
        body_text=(
            f"Здравствуйте, {user.first_name}!\n\n"
            f"Возврат по мероприятию «{event.title}» выполнен.\n"
            f"Сумма возврата: {refund.amount} {order.currency}.\n"
            "Билеты аннулированы; места снова доступны для продажи.\n"
        ),
        payload={
            "user_id": str(user.id),
            "order_id": str(order.id),
            "event_id": event.id,
            "refund_id": str(refund.id),
        },
    )


async def send_email(message: EmailOutbox) -> None:
    email = EmailMessage()
    email["From"] = formataddr((settings.smtp_from_name, settings.smtp_from_email))
    email["To"] = message.recipient
    email["Subject"] = message.subject
    email.set_content(message.body_text)
    password = settings.smtp_password.get_secret_value() if settings.smtp_password else None
    await aiosmtplib.send(
        email,
        hostname=settings.smtp_host,
        port=settings.smtp_port,
        username=settings.smtp_username,
        password=password,
        use_tls=settings.smtp_use_tls,
        start_tls=settings.smtp_start_tls,
        timeout=15,
    )
