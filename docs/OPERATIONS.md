# Email, мониторинг и Kubernetes

## Email

Письма не отправляются из HTTP-запроса напрямую. Регистрация, успешная оплата и завершённый
возврат добавляют сообщение в таблицу `email_outbox` в той же транзакции, что и бизнес-операция.
Worker забирает записи через `FOR UPDATE SKIP LOCKED`, поэтому можно запускать несколько его
реплик. При ошибке SMTP применяется экспоненциальная задержка; после `EMAIL_MAX_ATTEMPTS`
сообщение остаётся в статусе `FAILED` для диагностики.

Шаблоны:

- `welcome` — после регистрации;
- `purchase_confirmation` — после успешной оплаты, с номерами билетов;
- `refund_confirmation` — после подтверждения возврата.

Основные настройки: `EMAIL_ENABLED`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`,
`SMTP_PASSWORD`, `SMTP_USE_TLS`, `SMTP_START_TLS`, `SMTP_FROM_EMAIL` и
`EMAIL_RETRY_BASE_SECONDS`. Для SMTPS обычно используется `SMTP_USE_TLS=true`; для SMTP с
STARTTLS — `SMTP_START_TLS=true`. Одновременно включать оба режима не нужно.

В Docker Compose используется Mailpit:

- SMTP: `localhost:1025`;
- веб-интерфейс писем: <http://localhost:8025>.

## Повторная продажа возвращённых мест

После одобрения возврата старый билет получает статус `REFUNDED`, платёж — `REFUNDED`, заказ —
`REFUNDED`, а `event_seat` атомарно возвращается в `AVAILABLE`. История старого заказа и билета
сохраняется. Ограничение `order_items` действует на пару `(order_id, event_seat_id)`, поэтому то
же физическое место может появиться в новом заказе и получить новый активный билет.

Изменение схемы находится в Alembic-ревизии `20260717_0002`:

```bash
alembic upgrade head
```

## Prometheus и Grafana

API публикует метрики на `/metrics`, worker — на порту `9000`. Собираются HTTP request rate и
latency, платежи, бронирования, возвраты, доставка писем, размер email-outbox и освобождённые
просроченные брони. Метки HTTP используют шаблон маршрута (`/orders/{order_id}`), а не реальные
UUID, поэтому cardinality остаётся ограниченной.

После `docker compose up --build` доступны:

- SeatLock Web: <http://localhost:8088>;
- SeatLock API: <http://localhost:8000>;
- Prometheus: <http://localhost:9090>;
- Grafana: <http://localhost:3000>;
- Mailpit: <http://localhost:8025>.

Grafana автоматически получает datasource Prometheus и dashboard **SeatLock Overview**.
Локальные логин и пароль по умолчанию — `admin` / `admin`; задайте
`GRAFANA_ADMIN_PASSWORD` перед любым общедоступным развёртыванием.

Конфигурация находится в `monitoring/prometheus` и `monitoring/grafana`. Dashboard показывает
request rate, p95 latency, 5xx, платежи, бронирования, email и обработку просроченных броней.

## Kubernetes

Манифесты `k8s/base` содержат:

- два frontend pod с адаптивным React-интерфейсом, probes и HPA;
- два API pod с readiness/liveness probes, HPA и PodDisruptionBudget;
- два worker pod с безопасным конкурентным разбором очередей;
- отдельный Alembic Job;
- PostgreSQL StatefulSet с PVC;
- Prometheus с Kubernetes service discovery и namespace-scoped RBAC;
- Grafana с provisioned datasource/dashboard;
- Services и Ingress для Web, API и Grafana.

Перед применением соберите и отправьте image, затем замените image и домены в
`k8s/base/kustomization.yaml` и `k8s/base/ingress.yaml`:

```bash
docker build -t registry.example.com/seatlock:1.1.0 .
docker push registry.example.com/seatlock:1.1.0
docker build -t registry.example.com/seatlock-web:1.2.0 frontend
docker push registry.example.com/seatlock-web:1.2.0
```

Создайте namespace и Secret. Файл с реальными значениями не должен попадать в Git:

```bash
kubectl apply -f k8s/base/namespace.yaml
cp k8s/base/secret.example.yaml k8s/base/secret.yaml
# Отредактируйте k8s/base/secret.yaml: пароли, DATABASE_URL, JWT и SMTP.
kubectl apply -f k8s/base/secret.yaml
kubectl apply -k k8s/base
```

Проверка rollout и миграции:

```bash
kubectl -n seatlock wait --for=condition=complete job/seatlock-migrate --timeout=180s
kubectl -n seatlock rollout status deployment/seatlock-api
kubectl -n seatlock rollout status deployment/seatlock-frontend
kubectl -n seatlock rollout status deployment/seatlock-worker
kubectl -n seatlock get pods,svc,ingress
```

Для production рекомендуется внешний управляемый PostgreSQL, TLS на Ingress, внешний SMTP,
сетевые политики, backup/restore и постоянные хранилища для Prometheus/Grafana. Встроенные
StatefulSet и `emptyDir` мониторинга предназначены как переносимая стартовая конфигурация.
