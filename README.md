# SeatLock

Версия 1.2 добавляет полноценный адаптивный веб-интерфейс для покупателя, организатора и
администратора. Также в проект входят transactional email-outbox, повторная продажа возвращённых
мест, метрики Prometheus, автоматически настроенный dashboard Grafana и Kubernetes-манифесты.
Инструкции по эксплуатации: [email, мониторинг и Kubernetes](docs/OPERATIONS.md).

SeatLock — асинхронный REST API для безопасного бронирования билетов на мероприятия.
Проект построен на FastAPI, PostgreSQL и SQLAlchemy 2.0 и защищает места от двойного
бронирования с помощью транзакций и блокировок строк `SELECT ... FOR UPDATE`.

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

Интеграционные тесты используют PostgreSQL из `docker-compose.yml`. Основные API имеют
префикс `/api/v1`; `/health` проверяет реальное соединение с БД.

Для локального запуска PostgreSQL опубликован на `localhost:55432`, чтобы не конфликтовать
с уже установленной СУБД. Пример запуска concurrency-теста:

```bash
TEST_DATABASE_URL=postgresql+asyncpg://seatlock:seatlock@localhost:55432/seatlock \
pytest -m concurrency
```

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
