# SeatLock

Сервис бронирования билетов на мероприятия. Покупатель выбирает место в зале и получает электронный билет после тестовой оплаты.

[Быстрый запуск](#быстрый-запуск) · [API](docs/API.md) · [Тестирование](docs/TESTING.md)

Backend написан на FastAPI и SQLAlchemy, данные хранятся в PostgreSQL. Веб-интерфейс работает на React и TypeScript. Сервис запускается через Docker Compose.

## Как работает бронь

Я спроектировал API и базу данных, написал серверную часть и веб-интерфейс. В проекте работают бронь, заказ, тестовая оплата и возврат.

Два покупателя могут выбрать одно и то же место. При создании брони PostgreSQL блокирует строку с этим местом. Когда блокировка снимается, следующий запрос проверяет, свободно ли оно. Если место уже занято, API возвращает `409`.

```mermaid
flowchart LR
    A["Два покупателя выбирают одно место"] --> B["PostgreSQL блокирует строку"]
    B --> C["Первый запрос создаёт бронь"]
    C --> D["Следующий запрос получает HTTP 409"]
```

[Тест с PostgreSQL](tests/integration/test_concurrent_booking.py) запускает 20 попыток забронировать одно место и проверяет, что бронь создаётся один раз. [Тест API](tests/api/test_booking_flow.py) отдельно проверяет ответ `409` для занятого места, оплату и возврат. Результат автоматической проверки доступен в [GitHub Actions](https://github.com/Berdichevski/SeatLock/actions/runs/29743313025).

## Возможности

- JWT access/refresh-аутентификация с ротацией refresh-токенов и Argon2-хешированием;
- роли `USER`, `ORGANIZER`, `ADMIN` и проверка владельца ресурса;
- площадки, залы, массовое создание до 10 000 мест и мероприятия;
- назначение цен, публикация, открытие и закрытие продаж;
- временная бронь нескольких мест на настраиваемый срок;
- защита от двойного бронирования на уровне PostgreSQL;
- идемпотентные заказы и тестовая оплата;
- автоматическая генерация электронных билетов;
- отмена, возврат и повторное выставление места на продажу;
- алгоритм подбора соседних мест `O(n log n)`;
- отдельный worker для просроченных броней и состояний мероприятий;
- единый формат ошибок, request ID, аудит и Swagger/OpenAPI.

## Быстрый запуск

1. Скопируйте `.env.example` в `.env` и замените `JWT_SECRET`.
2. Запустите сервисы:

   ```bash
   docker compose up --build
   ```

3. Откройте SeatLock: <http://localhost:8088>. Swagger доступен на <http://localhost:8000/docs>.

Frontend находится в `frontend/` и собирается на React, TypeScript и Vite. Для отдельного запуска
в режиме разработки выполните `pnpm install && pnpm dev` в этой директории; запросы к API будут
проксироваться на `localhost:8000`.

Миграции применяются контейнером `api` автоматически. Ручной запуск:

```bash
docker compose exec api alembic upgrade head
```

Для первоначального администратора:

```bash
docker compose exec api python -m scripts.create_admin admin@example.com 'strong-password'
```

Для презентационного каталога с площадками, залами, ценовыми зонами и 20 событиями:

```bash
docker compose exec api python -m scripts.seed_demo
```

Скрипт идемпотентен: повторный запуск обновляет безопасные демоданные и не создаёт дубли.
Демо-организатор: `demo.organizer@seatlock.local` / `SeatLock-Demo-2026`.

## Локальная разработка

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload
```

Проверки:

```bash
ruff check .
mypy app
pytest --cov=app --cov-report=term-missing
```

Для теста конкурентного бронирования используйте отдельную базу PostgreSQL. Команды запуска и сценарии приведены в [документации по тестированию](docs/TESTING.md). Основные маршруты API имеют префикс `/api/v1`. Маршрут `/health` проверяет соединение с БД.

## Ключевой сценарий

1. Администратор создаёт площадку, зал и места.
2. Организатор создаёт мероприятие, назначает цены, публикует его и открывает продажи.
3. Пользователь создаёт бронь через `POST /api/v1/reservations`.
4. Создаёт заказ с `Idempotency-Key` через `POST /api/v1/orders`.
5. Оплачивает его с новым `Idempotency-Key` через `POST /api/v1/orders/{id}/pay`.
6. Получает билет через `GET /api/v1/users/me/tickets`.

Подробности: [архитектура](docs/ARCHITECTURE.md), [API](docs/API.md),
[модель БД](docs/DATABASE.md), [тестирование](docs/TESTING.md),
[безопасность](docs/SECURITY.md), [оптимизация](docs/OPTIMIZATION.md).
