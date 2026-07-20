import uuid
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.security import hash_password
from app.db.models.entities import User, UserRole


async def register_and_login(client: AsyncClient, email: str, role: str = "USER") -> dict[str, str]:
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "strong-password",
            "first_name": "API",
            "last_name": "Tester",
            "role": role,
        },
    )
    assert response.status_code == 201
    login = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": "strong-password"}
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


async def seed_admin(
    client: AsyncClient, factory: async_sessionmaker[AsyncSession]
) -> dict[str, str]:
    async with factory() as session:
        session.add(
            User(
                email="admin@example.com",
                password_hash=hash_password("strong-password"),
                first_name="Admin",
                last_name="User",
                role=UserRole.ADMIN,
                is_active=True,
                is_verified=True,
            )
        )
        await session.commit()
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": "strong-password"},
    )
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


async def build_open_event(
    client: AsyncClient,
    admin_headers: dict[str, str],
    organizer_headers: dict[str, str],
) -> tuple[int, list[dict[str, object]]]:
    venue = await client.post(
        "/api/v1/venues",
        headers=admin_headers,
        json={
            "name": "Test Arena",
            "address": "Main street, 1",
            "city": "Moscow",
            "timezone": "Europe/Moscow",
        },
    )
    assert venue.status_code == 201, venue.text
    venue_id = venue.json()["id"]
    hall = await client.post(
        f"/api/v1/venues/{venue_id}/halls",
        headers=admin_headers,
        json={"name": "Main Hall"},
    )
    hall_id = hall.json()["id"]
    bulk = await client.post(
        f"/api/v1/halls/{hall_id}/seats/bulk",
        headers=admin_headers,
        json={
            "seats": [
                {
                    "section": "A",
                    "row": "1",
                    "number": str(number),
                    "coordinates": {"x": number * 10, "y": 10},
                }
                for number in range(1, 7)
            ]
        },
    )
    assert bulk.status_code == 201, bulk.text
    now = datetime.now(UTC)
    event = await client.post(
        "/api/v1/events",
        headers=organizer_headers,
        json={
            "hall_id": hall_id,
            "title": "Concurrency Concert",
            "category": "concert",
            "starts_at": (now + timedelta(days=2)).isoformat(),
            "ends_at": (now + timedelta(days=2, hours=2)).isoformat(),
            "sales_start_at": (now - timedelta(minutes=5)).isoformat(),
            "sales_end_at": (now + timedelta(days=1)).isoformat(),
            "base_price": "2500.00",
        },
    )
    assert event.status_code == 201, event.text
    event_id = event.json()["id"]
    published = await client.post(f"/api/v1/events/{event_id}/publish", headers=organizer_headers)
    assert published.status_code == 200
    opened = await client.post(f"/api/v1/events/{event_id}/open-sales", headers=organizer_headers)
    assert opened.status_code == 200
    seats = await client.get(f"/api/v1/events/{event_id}/seats")
    return event_id, seats.json()


async def test_complete_booking_payment_ticket_and_refund_flow(
    client: AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    admin = await seed_admin(client, session_factory)
    organizer = await register_and_login(client, "organizer@example.com", "ORGANIZER")
    user = await register_and_login(client, "buyer@example.com")
    competitor = await register_and_login(client, "competitor@example.com")
    event_id, seats = await build_open_event(client, admin, organizer)

    assert len(seats) == 6
    assert all(item["status"] == "AVAILABLE" for item in seats)
    physical_seat_id = int(seats[0]["seat_id"])
    reservation = await client.post(
        "/api/v1/reservations",
        headers=user,
        json={"event_id": event_id, "seat_ids": [physical_seat_id]},
    )
    assert reservation.status_code == 201, reservation.text
    reservation_id = reservation.json()["id"]
    assert (
        await client.get(f"/api/v1/reservations/{reservation_id}", headers=user)
    ).status_code == 200
    assert len((await client.get("/api/v1/users/me/reservations", headers=user)).json()) == 1

    conflict = await client.post(
        "/api/v1/reservations",
        headers=competitor,
        json={"event_id": event_id, "seat_ids": [physical_seat_id]},
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "SEAT_NOT_AVAILABLE"

    order_headers = {**user, "Idempotency-Key": "create-order-0001"}
    order = await client.post(
        "/api/v1/orders",
        headers=order_headers,
        json={"reservation_id": reservation_id, "currency": "RUB"},
    )
    assert order.status_code == 201, order.text
    order_id = order.json()["id"]
    repeated_order = await client.post(
        "/api/v1/orders",
        headers=order_headers,
        json={"reservation_id": reservation_id, "currency": "RUB"},
    )
    assert repeated_order.json()["id"] == order_id
    idempotency_conflict = await client.post(
        "/api/v1/orders",
        headers=order_headers,
        json={"reservation_id": reservation_id, "currency": "USD"},
    )
    assert idempotency_conflict.status_code == 409

    pay_headers = {**user, "Idempotency-Key": "pay-order-0000001"}
    paid = await client.post(
        f"/api/v1/orders/{order_id}/pay",
        headers=pay_headers,
        json={"outcome": "success"},
    )
    assert paid.status_code == 200, paid.text
    assert paid.json()["status"] == "PAID"
    assert len(paid.json()["tickets"]) == 1
    ticket_id = paid.json()["tickets"][0]["id"]
    organizer_orders = await client.get("/api/v1/organizer/orders", headers=organizer)
    assert organizer_orders.status_code == 200
    assert organizer_orders.json()[0]["id"] == order_id
    repeated_payment = await client.post(
        f"/api/v1/orders/{order_id}/pay",
        headers=pay_headers,
        json={"outcome": "success"},
    )
    assert repeated_payment.json()["id"] == order_id
    payment_conflict = await client.post(
        f"/api/v1/orders/{order_id}/pay",
        headers=pay_headers,
        json={"outcome": "failure"},
    )
    assert payment_conflict.status_code == 409

    my_orders = await client.get("/api/v1/users/me/orders", headers=user)
    assert my_orders.status_code == 200
    assert my_orders.json()[0]["id"] == order_id
    my_tickets = await client.get("/api/v1/users/me/tickets", headers=user)
    assert my_tickets.json()[0]["id"] == ticket_id
    ticket = await client.get(f"/api/v1/tickets/{ticket_id}", headers=user)
    assert ticket.status_code == 200

    download = await client.get(f"/api/v1/tickets/{ticket_id}/download", headers=user)
    assert "SeatLock electronic ticket" in download.text
    refund = await client.post(
        "/api/v1/refunds",
        headers={**user, "Idempotency-Key": "refund-order-001"},
        json={"order_id": order_id, "reason": "Cannot attend"},
    )
    assert refund.status_code == 201, refund.text
    organizer_refunds = await client.get(
        "/api/v1/organizer/refunds?status=REQUESTED", headers=organizer
    )
    assert organizer_refunds.status_code == 200
    assert organizer_refunds.json()[0]["id"] == refund.json()["id"]
    approved = await client.post(
        f"/api/v1/refunds/{refund.json()['id']}/approve", headers=organizer
    )
    assert approved.json()["status"] == "COMPLETED"
    invalid_after_refund = await client.post(
        f"/api/v1/tickets/{ticket_id}/validate", headers=organizer
    )
    assert invalid_after_refund.status_code == 409
    my_refunds = await client.get("/api/v1/users/me/refunds", headers=user)
    assert my_refunds.json()[0]["status"] == "COMPLETED"

    returned_seats = (await client.get(f"/api/v1/events/{event_id}/seats")).json()
    returned = next(item for item in returned_seats if item["seat_id"] == physical_seat_id)
    assert returned["status"] == "AVAILABLE"
    resale_reservation = await client.post(
        "/api/v1/reservations",
        headers=competitor,
        json={"event_id": event_id, "seat_ids": [physical_seat_id]},
    )
    assert resale_reservation.status_code == 201, resale_reservation.text
    resale_order = await client.post(
        "/api/v1/orders",
        headers={**competitor, "Idempotency-Key": "returned-seat-order"},
        json={"reservation_id": resale_reservation.json()["id"]},
    )
    assert resale_order.status_code == 201, resale_order.text
    resale_paid = await client.post(
        f"/api/v1/orders/{resale_order.json()['id']}/pay",
        headers={**competitor, "Idempotency-Key": "returned-seat-payment"},
        json={"outcome": "success"},
    )
    assert resale_paid.status_code == 200, resale_paid.text
    assert resale_paid.json()["tickets"][0]["id"] != ticket_id
    assert resale_paid.json()["tickets"][0]["status"] == "ACTIVE"

    second_reservation = await client.post(
        "/api/v1/reservations",
        headers=user,
        json={"event_id": event_id, "seat_ids": [int(seats[1]["seat_id"])]},
    )
    second_order = await client.post(
        "/api/v1/orders",
        headers={**user, "Idempotency-Key": "second-order-key"},
        json={"reservation_id": second_reservation.json()["id"]},
    )
    second_paid = await client.post(
        f"/api/v1/orders/{second_order.json()['id']}/pay",
        headers={**user, "Idempotency-Key": "second-payment-key"},
        json={"outcome": "success"},
    )
    second_ticket_id = second_paid.json()["tickets"][0]["id"]
    validated = await client.post(f"/api/v1/tickets/{second_ticket_id}/validate", headers=organizer)
    assert validated.json()["status"] == "USED"
    used_refund = await client.post(
        "/api/v1/refunds",
        headers={**user, "Idempotency-Key": "used-ticket-refund"},
        json={"order_id": second_order.json()["id"], "reason": "Too late"},
    )
    assert used_refund.status_code == 409

    third_reservation = await client.post(
        "/api/v1/reservations",
        headers=user,
        json={"event_id": event_id, "seat_ids": [int(seats[2]["seat_id"])]},
    )
    third_order = await client.post(
        "/api/v1/orders",
        headers={**user, "Idempotency-Key": "third-order-key"},
        json={"reservation_id": third_reservation.json()["id"]},
    )
    await client.post(
        f"/api/v1/orders/{third_order.json()['id']}/pay",
        headers={**user, "Idempotency-Key": "third-payment-key"},
        json={"outcome": "success"},
    )
    rejected_refund = await client.post(
        "/api/v1/refunds",
        headers={**user, "Idempotency-Key": "rejected-refund-key"},
        json={"order_id": third_order.json()["id"], "reason": "Changed plans"},
    )
    rejected_id = rejected_refund.json()["id"]
    assert (await client.get(f"/api/v1/refunds/{rejected_id}", headers=user)).status_code == 200
    rejected = await client.post(f"/api/v1/refunds/{rejected_id}/reject", headers=organizer)
    assert rejected.json()["status"] == "REJECTED"


async def test_access_control_search_failed_payment_and_cancellation(
    client: AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    admin = await seed_admin(client, session_factory)
    organizer = await register_and_login(client, "org2@example.com", "ORGANIZER")
    user = await register_and_login(client, "buyer2@example.com")
    event_id, seats = await build_open_event(client, admin, organizer)

    forbidden = await client.post(
        "/api/v1/venues",
        headers=user,
        json={"name": "No", "address": "No", "city": "No"},
    )
    assert forbidden.status_code == 403

    search = await client.post(
        f"/api/v1/events/{event_id}/seats/search",
        json={"count": 3, "preferences": {"section": "A", "adjacent": True}},
    )
    assert search.status_code == 200, search.text
    assert len(search.json()["seats"]) == 3

    seat_id = int(seats[-1]["seat_id"])
    reservation = await client.post(
        "/api/v1/reservations",
        headers=user,
        json={"event_id": event_id, "seat_ids": [seat_id]},
    )
    order = await client.post(
        "/api/v1/orders",
        headers={**user, "Idempotency-Key": "failed-order-001"},
        json={"reservation_id": reservation.json()["id"]},
    )
    failed = await client.post(
        f"/api/v1/orders/{order.json()['id']}/pay",
        headers={**user, "Idempotency-Key": "failed-payment-01"},
        json={"outcome": "failure"},
    )
    assert failed.json()["status"] == "PAYMENT_FAILED"
    cancelled = await client.post(
        f"/api/v1/orders/{order.json()['id']}/cancel",
        headers={**user, "Idempotency-Key": "cancel-order-0001"},
    )
    assert cancelled.json()["status"] == "CANCELLED"
    assert (await client.get(f"/api/v1/orders/{order.json()['id']}", headers=user)).json()[
        "status"
    ] == "CANCELLED"

    free_seat_id = int(seats[0]["seat_id"])
    active = await client.post(
        "/api/v1/reservations",
        headers=user,
        json={"event_id": event_id, "seat_ids": [free_seat_id]},
    )
    cancelled_reservation = await client.delete(
        f"/api/v1/reservations/{active.json()['id']}", headers=user
    )
    assert cancelled_reservation.json()["status"] == "CANCELLED"


async def test_management_crud_event_lifecycle_and_analytics(
    client: AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    admin = await seed_admin(client, session_factory)
    organizer = await register_and_login(client, "manager@example.com", "ORGANIZER")
    other_organizer = await register_and_login(client, "other-manager@example.com", "ORGANIZER")

    venue = await client.post(
        "/api/v1/venues",
        headers=admin,
        json={"name": "Lifecycle Venue", "address": "A", "city": "Kazan"},
    )
    venue_id = venue.json()["id"]
    assert (await client.get("/api/v1/venues?city=Kazan")).json()[0]["id"] == venue_id
    assert (await client.get(f"/api/v1/venues/{venue_id}")).status_code == 200
    updated_venue = await client.patch(
        f"/api/v1/venues/{venue_id}", headers=admin, json={"address": "B"}
    )
    assert updated_venue.json()["address"] == "B"

    hall = await client.post(
        f"/api/v1/venues/{venue_id}/halls",
        headers=admin,
        json={"name": "Lifecycle Hall"},
    )
    hall_id = hall.json()["id"]
    assert (await client.get(f"/api/v1/venues/{venue_id}/halls")).status_code == 200
    assert (await client.get(f"/api/v1/halls/{hall_id}")).status_code == 200
    updated_hall = await client.patch(
        f"/api/v1/halls/{hall_id}", headers=admin, json={"description": "Updated"}
    )
    assert updated_hall.json()["description"] == "Updated"

    single_seat = await client.post(
        f"/api/v1/halls/{hall_id}/seats",
        headers=admin,
        json={"section": "B", "row": "1", "number": "1"},
    )
    seat_id = single_seat.json()["id"]
    updated_seat = await client.patch(
        f"/api/v1/seats/{seat_id}", headers=admin, json={"seat_type": "VIP"}
    )
    assert updated_seat.json()["seat_type"] == "VIP"
    await client.post(
        f"/api/v1/halls/{hall_id}/seats/bulk",
        headers=admin,
        json={
            "seats": [{"section": "B", "row": "1", "number": str(number)} for number in range(2, 5)]
        },
    )
    seats = (await client.get(f"/api/v1/halls/{hall_id}/seats")).json()
    assert len(seats) == 4

    now = datetime.now(UTC)
    event_payload = {
        "hall_id": hall_id,
        "title": "Lifecycle Event",
        "category": "theatre",
        "starts_at": (now + timedelta(days=4)).isoformat(),
        "ends_at": (now + timedelta(days=4, hours=2)).isoformat(),
        "sales_start_at": (now - timedelta(minutes=1)).isoformat(),
        "sales_end_at": (now + timedelta(days=3)).isoformat(),
        "base_price": "500.00",
    }
    event = await client.post("/api/v1/events", headers=organizer, json=event_payload)
    assert event.status_code == 201, event.text
    event_id = event.json()["id"]
    own_events = await client.get("/api/v1/organizer/events", headers=organizer)
    assert own_events.status_code == 200
    assert own_events.json()[0]["id"] == event_id
    assert (await client.get("/api/v1/organizer/events", headers=other_organizer)).json() == []
    assert (await client.get("/api/v1/organizer/events", headers=admin)).json()[0]["id"] == event_id

    users = await client.get(
        "/api/v1/admin/users?search=manager&role=ORGANIZER", headers=admin
    )
    assert users.status_code == 200
    manager = next(item for item in users.json() if item["email"] == "manager@example.com")
    verified = await client.patch(
        f"/api/v1/admin/users/{manager['id']}",
        headers=admin,
        json={"is_verified": True},
    )
    assert verified.json()["is_verified"] is True
    assert (
        await client.patch(
            f"/api/v1/admin/users/{uuid.uuid4()}",
            headers=admin,
            json={"is_active": False},
        )
    ).status_code == 404
    admin_me = (await client.get("/api/v1/users/me", headers=admin)).json()
    self_lockout = await client.patch(
        f"/api/v1/admin/users/{admin_me['id']}",
        headers=admin,
        json={"role": "USER"},
    )
    assert self_lockout.status_code == 409
    forbidden = await client.patch(
        f"/api/v1/events/{event_id}", headers=other_organizer, json={"title": "Stolen"}
    )
    assert forbidden.status_code == 403
    edited = await client.patch(
        f"/api/v1/events/{event_id}", headers=organizer, json={"title": "Edited Event"}
    )
    assert edited.json()["title"] == "Edited Event"
    prices = await client.post(
        f"/api/v1/events/{event_id}/seats/prices",
        headers=organizer,
        json={"prices": [{"seat_id": seat_id, "price": "750.00"}]},
    )
    assert prices.json()[0]["price"] == "750.00"

    published = await client.post(f"/api/v1/events/{event_id}/publish", headers=organizer)
    assert published.json()["status"] == "PUBLISHED"
    public_event = await client.get(f"/api/v1/events/{event_id}")
    assert public_event.json()["title"] == "Edited Event"
    listed = await client.get("/api/v1/events?city=Kazan&category=theatre&sort=-starts_at")
    assert listed.json()[0]["id"] == event_id
    public_seats = (await client.get(f"/api/v1/events/{event_id}/seats")).json()
    detail = await client.get(f"/api/v1/events/{event_id}/seats/{public_seats[0]['id']}")
    assert detail.status_code == 200
    non_adjacent = await client.post(
        f"/api/v1/events/{event_id}/seats/search",
        json={"count": 2, "preferences": {"adjacent": False, "seat_type": "VIP"}},
    )
    assert non_adjacent.status_code == 404

    opened = await client.post(f"/api/v1/events/{event_id}/open-sales", headers=organizer)
    assert opened.json()["status"] == "SALES_OPEN"
    seat_edit_conflict = await client.patch(
        f"/api/v1/seats/{seat_id}", headers=admin, json={"number": "99"}
    )
    assert seat_edit_conflict.status_code == 409
    analytics = await client.get(
        f"/api/v1/organizer/events/{event_id}/analytics", headers=organizer
    )
    assert analytics.status_code == 200, analytics.text
    assert analytics.json()["total_seats"] == 4
    assert (await client.get("/api/v1/organizer/reports", headers=organizer)).status_code == 200
    assert (
        await client.get(f"/api/v1/organizer/events/{event_id}/analytics", headers=other_organizer)
    ).status_code == 403

    closed = await client.post(f"/api/v1/events/{event_id}/close-sales", headers=organizer)
    assert closed.json()["status"] == "SALES_CLOSED"
    reopened = await client.post(f"/api/v1/events/{event_id}/open-sales", headers=organizer)
    assert reopened.json()["status"] == "SALES_OPEN"
    cancelled = await client.post(f"/api/v1/events/{event_id}/cancel", headers=organizer)
    assert cancelled.json()["status"] == "CANCELLED"
    assert (await client.get(f"/api/v1/events/{event_id}")).status_code == 404
    audit_logs = await client.get("/api/v1/admin/audit-logs?action=EVENT", headers=admin)
    assert audit_logs.status_code == 200
    assert audit_logs.json()

    draft = await client.post(
        "/api/v1/events",
        headers=organizer,
        json={**event_payload, "title": "Disposable Draft"},
    )
    assert (
        await client.delete(f"/api/v1/events/{draft.json()['id']}", headers=organizer)
    ).status_code == 204

    empty_venue = await client.post(
        "/api/v1/venues",
        headers=admin,
        json={"name": "Disposable", "address": "A", "city": "C"},
    )
    empty_venue_id = empty_venue.json()["id"]
    empty_hall = await client.post(
        f"/api/v1/venues/{empty_venue_id}/halls",
        headers=admin,
        json={"name": "Disposable"},
    )
    disposable_seat = await client.post(
        f"/api/v1/halls/{empty_hall.json()['id']}/seats",
        headers=admin,
        json={"section": "A", "row": "1", "number": "1"},
    )
    assert (
        await client.delete(f"/api/v1/seats/{disposable_seat.json()['id']}", headers=admin)
    ).status_code == 204
    assert (
        await client.delete(f"/api/v1/halls/{empty_hall.json()['id']}", headers=admin)
    ).status_code == 204
    assert (
        await client.delete(f"/api/v1/venues/{empty_venue_id}", headers=admin)
    ).status_code == 204
