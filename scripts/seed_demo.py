"""Create an idempotent, presentation-ready SeatLock demo catalog."""

# ruff: noqa: RUF001 -- Russian demo copy intentionally uses Cyrillic characters.

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from app.core.security import hash_password
from app.db.models.entities import (
    Event,
    EventSeat,
    EventSeatStatus,
    EventStatus,
    Hall,
    Order,
    Seat,
    User,
    UserRole,
    Venue,
)
from app.db.session import SessionFactory, engine
from app.services.utils import add_audit_log

DEMO_EMAIL = "demo.organizer@seatlock.local"
DEMO_PASSWORD = "SeatLock-Demo-2026"


@dataclass(frozen=True, slots=True)
class VenueSpec:
    key: str
    name: str
    description: str
    address: str
    city: str
    timezone: str
    hall_name: str
    hall_description: str
    rows: int
    seats_per_row: int


@dataclass(frozen=True, slots=True)
class EventSpec:
    hall: str
    title: str
    description: str
    category: str
    age_limit: int
    days_from_now: int
    start_hour: int
    duration_hours: int
    base_price: Decimal


VENUES = (
    VenueSpec(
        "msk_music",
        "Север Холл",
        "Современная концертная площадка с камерной акустикой и панорамным фойе.",
        "Ленинградский проспект, 36",
        "Москва",
        "Europe/Moscow",
        "Большой зал",
        "Главная сцена для концертов, фестивалей и специальных проектов.",
        12,
        18,
    ),
    VenueSpec(
        "msk_theatre",
        "Театр «Линия»",
        "Новая драматическая сцена в центре Москвы.",
        "Страстной бульвар, 8",
        "Москва",
        "Europe/Moscow",
        "Основная сцена",
        "Классический зрительный зал с отличной видимостью из каждого сектора.",
        10,
        16,
    ),
    VenueSpec(
        "spb",
        "Новая сцена на Неве",
        "Музыкальное и мультимедийное пространство на Петроградской стороне.",
        "Петровская набережная, 14",
        "Санкт-Петербург",
        "Europe/Moscow",
        "Зал «Нева»",
        "Трансформируемый зал для концертов, кино и лекций.",
        11,
        18,
    ),
    VenueSpec(
        "ekb",
        "Уральский концертный зал",
        "Городская площадка для больших концертов и спортивных шоу.",
        "улица Малышева, 51",
        "Екатеринбург",
        "Asia/Yekaterinburg",
        "Главная арена",
        "Амфитеатр с широкими проходами и центральным партером.",
        12,
        20,
    ),
    VenueSpec(
        "kazan",
        "Зал на Казанке",
        "Культурный центр на набережной с видом на историческую часть города.",
        "улица Сибгата Хакима, 4",
        "Казань",
        "Europe/Moscow",
        "Панорамный зал",
        "Уютный зал для театра, музыки и городских встреч.",
        9,
        16,
    ),
    VenueSpec(
        "sochi",
        "Морской амфитеатр",
        "Открытая площадка рядом с морским портом.",
        "Приморская улица, 3",
        "Сочи",
        "Europe/Moscow",
        "Амфитеатр",
        "Летняя сцена с мягким вечерним светом и видом на море.",
        10,
        20,
    ),
    VenueSpec(
        "nsk",
        "Сибирь Арт Холл",
        "Многофункциональный центр музыки, науки и современного искусства.",
        "Красный проспект, 25",
        "Новосибирск",
        "Asia/Novosibirsk",
        "Зал «Тайга»",
        "Просторный зал с современной сценической механикой.",
        10,
        18,
    ),
    VenueSpec(
        "nn",
        "Волга Холл",
        "Событийное пространство на Стрелке для театра, кино и фестивалей.",
        "Волжская набережная, 1",
        "Нижний Новгород",
        "Europe/Moscow",
        "Зал «Горизонт»",
        "Лаконичный зал с высокой сценой и ступенчатым амфитеатром.",
        10,
        16,
    ),
)


EVENTS = (
    EventSpec(
        "msk_music",
        "Симфония северного сияния",
        "Большой оркестр, живой хор и световая партитура, вдохновлённая небом Заполярья.",
        "concert",
        6,
        2,
        19,
        2,
        Decimal("2800"),
    ),
    EventSpec(
        "msk_music",
        "Неоновый пульс",
        "Электронная музыка, аналоговые синтезаторы и новая сценография в одном большом лайве.",
        "concert",
        16,
        9,
        20,
        3,
        Decimal("2400"),
    ),
    EventSpec(
        "msk_theatre",
        "«Чайка». Премьера",
        "Современное прочтение Чехова о свободе, выборе и цене настоящего чувства.",
        "theatre",
        12,
        4,
        19,
        3,
        Decimal("1700"),
    ),
    EventSpec(
        "msk_theatre",
        "Щелкунчик. Новая история",
        "Семейный спектакль с балетом, теневым театром и музыкой Чайковского.",
        "theatre",
        6,
        12,
        18,
        2,
        Decimal("2100"),
    ),
    EventSpec(
        "spb",
        "Космос внутри",
        "Астрофизик и научный журналист объяснят, как звёздное вещество "
        "стало частью каждого из нас.",
        "lecture",
        12,
        3,
        19,
        2,
        Decimal("900"),
    ),
    EventSpec(
        "spb",
        "Джаз над Невой",
        "Вечер авторского джаза: рояль, контрабас, духовые и ритм большого города.",
        "concert",
        12,
        7,
        20,
        2,
        Decimal("1900"),
    ),
    EventSpec(
        "spb",
        "Ночь короткого метра",
        "Десять новых короткометражных фильмов и разговор с режиссёрами после показа.",
        "cinema",
        18,
        15,
        21,
        3,
        Decimal("700"),
    ),
    EventSpec(
        "ekb",
        "Уральское дерби",
        "Главный матч месяца: быстрый темп, принципиальные соперники и полный зал.",
        "sport",
        0,
        4,
        18,
        2,
        Decimal("1200"),
    ),
    EventSpec(
        "ekb",
        "Рок на заводе",
        "Фестиваль новой уральской сцены: шесть групп, две специальные "
        "коллаборации и мощный финал.",
        "festival",
        16,
        10,
        17,
        5,
        Decimal("1800"),
    ),
    EventSpec(
        "ekb",
        "Наука удивлять",
        "Интерактивная лекция о технологиях, которые ещё недавно казались фантастикой.",
        "lecture",
        10,
        18,
        18,
        2,
        Decimal("800"),
    ),
    EventSpec(
        "kazan",
        "Голоса Волги",
        "Фольклор без музейной пыли: традиционные мотивы в современной оркестровке.",
        "concert",
        6,
        5,
        19,
        2,
        Decimal("1500"),
    ),
    EventSpec(
        "kazan",
        "Комедия «Соседи сверху»",
        "Лёгкая городская комедия о ремонте, дружбе и слишком тонких стенах.",
        "theatre",
        12,
        14,
        19,
        2,
        Decimal("1300"),
    ),
    EventSpec(
        "sochi",
        "Музыка у моря",
        "Закатный фестиваль с инди-попом, акустическими сетами и морским воздухом.",
        "festival",
        12,
        6,
        18,
        4,
        Decimal("2200"),
    ),
    EventSpec(
        "sochi",
        "Премьера «Горизонт»",
        "Драма о путешествии к морю, снятая молодыми авторами на юге России.",
        "cinema",
        16,
        13,
        20,
        2,
        Decimal("650"),
    ),
    EventSpec(
        "nsk",
        "Сибирский камерный оркестр",
        "Моцарт, Шостакович и музыка современных композиторов в одной программе.",
        "concert",
        6,
        3,
        19,
        2,
        Decimal("1600"),
    ),
    EventSpec(
        "nsk",
        "Мозг и будущее",
        "Нейробиолог расскажет, как память, внимание и искусственный интеллект меняют обучение.",
        "lecture",
        12,
        8,
        18,
        2,
        Decimal("750"),
    ),
    EventSpec(
        "nsk",
        "Финал Кубка Сибири",
        "Решающий матч сезона и церемония награждения сразу после финального свистка.",
        "sport",
        0,
        16,
        17,
        3,
        Decimal("1100"),
    ),
    EventSpec(
        "nn",
        "Волга. Открытый воздух",
        "Городской фестиваль музыки, света и локальной гастрономии.",
        "festival",
        6,
        5,
        17,
        5,
        Decimal("1700"),
    ),
    EventSpec(
        "nn",
        "Театр теней «Луна»",
        "Поэтический спектакль без слов для детей и взрослых.",
        "theatre",
        6,
        11,
        18,
        2,
        Decimal("950"),
    ),
    EventSpec(
        "nn",
        "Авторское кино: Новый взгляд",
        "Три фестивальные премьеры и обсуждение с кинокритиком.",
        "cinema",
        16,
        20,
        19,
        4,
        Decimal("600"),
    ),
)


def build_seats(spec: VenueSpec, hall_id: int) -> list[Seat]:
    seats: list[Seat] = []
    for row in range(1, spec.rows + 1):
        if row <= 4:
            section = "Партер"
        elif row <= 8:
            section = "Амфитеатр"
        else:
            section = "Балкон"
        center = (spec.seats_per_row + 1) / 2
        for number in range(1, spec.seats_per_row + 1):
            distance = abs(number - center)
            if row <= 2 and distance <= 3:
                seat_type = "VIP"
            elif row <= 5 and distance <= 5:
                seat_type = "PREMIUM"
            else:
                seat_type = "STANDARD"
            seats.append(
                Seat(
                    hall_id=hall_id,
                    section=section,
                    row=str(row),
                    number=str(number),
                    seat_type=seat_type,
                    coordinates={"x": number * 44, "y": row * 48},
                    is_active=True,
                )
            )
    return seats


def price_for(base_price: Decimal, seat: Seat) -> Decimal:
    multiplier = Decimal("1")
    if seat.section == "Балкон":
        multiplier = Decimal("0.8")
    if seat.seat_type == "PREMIUM":
        multiplier = Decimal("1.3")
    elif seat.seat_type == "VIP":
        multiplier = Decimal("1.7")
    return (base_price * multiplier).quantize(Decimal("1"))


async def seed_demo() -> dict[str, int]:
    created = {"venues": 0, "halls": 0, "seats": 0, "events": 0}
    async with SessionFactory() as session:
        organizer = (
            await session.execute(select(User).where(User.email == DEMO_EMAIL))
        ).scalar_one_or_none()
        if organizer is None:
            organizer = User(
                email=DEMO_EMAIL,
                password_hash=hash_password(DEMO_PASSWORD),
                first_name="Алексей",
                last_name="Демо",
                role=UserRole.ORGANIZER,
                is_active=True,
                is_verified=True,
            )
            session.add(organizer)
            await session.flush()
        else:
            organizer.role = UserRole.ORGANIZER
            organizer.is_active = True
            organizer.is_verified = True
            organizer.password_hash = hash_password(DEMO_PASSWORD)

        halls: dict[str, Hall] = {}
        venue_timezones: dict[str, ZoneInfo] = {}
        for venue_spec in VENUES:
            venue = (
                await session.execute(
                    select(Venue).where(
                        Venue.name == venue_spec.name,
                        Venue.city == venue_spec.city,
                    )
                )
            ).scalar_one_or_none()
            if venue is None:
                venue = Venue(
                    name=venue_spec.name,
                    description=venue_spec.description,
                    address=venue_spec.address,
                    city=venue_spec.city,
                    timezone=venue_spec.timezone,
                )
                session.add(venue)
                await session.flush()
                created["venues"] += 1

            hall = (
                await session.execute(
                    select(Hall).where(
                        Hall.venue_id == venue.id,
                        Hall.name == venue_spec.hall_name,
                    )
                )
            ).scalar_one_or_none()
            if hall is None:
                hall = Hall(
                    venue_id=venue.id,
                    name=venue_spec.hall_name,
                    description=venue_spec.hall_description,
                    capacity=0,
                )
                session.add(hall)
                await session.flush()
                created["halls"] += 1

            seat_count = (
                await session.execute(
                    select(func.count()).select_from(Seat).where(Seat.hall_id == hall.id)
                )
            ).scalar_one()
            if seat_count == 0:
                new_seats = build_seats(venue_spec, hall.id)
                session.add_all(new_seats)
                hall.capacity = len(new_seats)
                created["seats"] += len(new_seats)
                await session.flush()
            else:
                hall.capacity = seat_count
            halls[venue_spec.key] = hall
            venue_timezones[venue_spec.key] = ZoneInfo(venue_spec.timezone)

        anchor = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
        for event_spec in EVENTS:
            event_timezone = venue_timezones[event_spec.hall]
            local_date = anchor.astimezone(event_timezone).date() + timedelta(
                days=event_spec.days_from_now
            )
            starts_at = datetime.combine(
                local_date,
                time(hour=event_spec.start_hour),
                tzinfo=event_timezone,
            ).astimezone(UTC)
            existing = (
                await session.execute(
                    select(Event).where(
                        Event.organizer_id == organizer.id,
                        Event.title == event_spec.title,
                    )
                )
            ).scalar_one_or_none()
            if existing is not None:
                order_count = (
                    await session.execute(
                        select(func.count()).select_from(Order).where(Order.event_id == existing.id)
                    )
                ).scalar_one()
                if order_count == 0:
                    existing.hall_id = halls[event_spec.hall].id
                    existing.description = event_spec.description
                    existing.category = event_spec.category
                    existing.age_limit = event_spec.age_limit
                    existing.starts_at = starts_at
                    existing.ends_at = starts_at + timedelta(hours=event_spec.duration_hours)
                    existing.sales_start_at = anchor - timedelta(days=7)
                    existing.sales_end_at = starts_at - timedelta(hours=1)
                    existing.status = EventStatus.SALES_OPEN
                continue

            event = Event(
                organizer_id=organizer.id,
                hall_id=halls[event_spec.hall].id,
                title=event_spec.title,
                description=event_spec.description,
                category=event_spec.category,
                age_limit=event_spec.age_limit,
                starts_at=starts_at,
                ends_at=starts_at + timedelta(hours=event_spec.duration_hours),
                sales_start_at=anchor - timedelta(days=7),
                sales_end_at=starts_at - timedelta(hours=1),
                status=EventStatus.SALES_OPEN,
            )
            session.add(event)
            await session.flush()
            seats = list(
                (
                    await session.execute(
                        select(Seat).where(Seat.hall_id == event.hall_id, Seat.is_active)
                    )
                ).scalars()
            )
            session.add_all(
                [
                    EventSeat(
                        event_id=event.id,
                        seat_id=seat.id,
                        price=price_for(event_spec.base_price, seat),
                        status=EventSeatStatus.AVAILABLE,
                        version=1,
                    )
                    for seat in seats
                ]
            )
            add_audit_log(
                session,
                user_id=organizer.id,
                action="event.demo_seeded",
                entity_type="event",
                entity_id=event.id,
                details={"hall_id": event.hall_id, "seat_count": len(seats)},
            )
            created["events"] += 1

        await session.commit()
    await engine.dispose()
    return created


if __name__ == "__main__":
    result = asyncio.run(seed_demo())
    print(
        "Demo catalog ready: "
        f"{result['venues']} venues, {result['halls']} halls, "
        f"{result['seats']} seats, {result['events']} events created."
    )
    print(f"Organizer login: {DEMO_EMAIL} / {DEMO_PASSWORD}")
