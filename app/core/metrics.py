from prometheus_client import Counter, Gauge, Histogram

HTTP_REQUESTS = Counter(
    "seatlock_http_requests_total",
    "Total HTTP requests handled by the API.",
    ("method", "route", "status"),
)
HTTP_REQUEST_DURATION = Histogram(
    "seatlock_http_request_duration_seconds",
    "HTTP request duration in seconds.",
    ("method", "route"),
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
)
RESERVATIONS = Counter(
    "seatlock_reservations_total",
    "Reservation results.",
    ("result",),
)
PAYMENTS = Counter(
    "seatlock_payments_total",
    "Payment results.",
    ("result",),
)
REFUNDS = Counter(
    "seatlock_refunds_total",
    "Refund workflow results.",
    ("result",),
)
EMAILS = Counter(
    "seatlock_emails_total",
    "Email delivery results.",
    ("result", "template"),
)
EXPIRED_RESERVATIONS_RELEASED = Counter(
    "seatlock_expired_reservations_released_total",
    "Expired reservations released by the worker.",
)
EMAIL_OUTBOX_PENDING = Gauge(
    "seatlock_email_outbox_pending",
    "Email messages waiting for delivery.",
)
