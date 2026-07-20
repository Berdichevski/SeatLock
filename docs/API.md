# API

Базовый URL: `/api/v1`. Интерактивная документация доступна в `/docs`, ReDoc — `/redoc`.

Запросы создания заказа, оплаты, отмены и возврата принимают заголовок `Idempotency-Key`.
Один ключ нельзя повторно использовать с другим телом запроса.

Публичный API мест скрывает внутреннюю причину недоступности и возвращает только
`AVAILABLE` или `UNAVAILABLE`. Защищённые методы используют Bearer access token.

Ошибки имеют форму:

```json
{
  "error": {
    "code": "SEAT_NOT_AVAILABLE",
    "message": "One or more selected seats are not available",
    "details": {"seat_ids": [101]},
    "request_id": "..."
  }
}
```

Полный и всегда актуальный контракт находится в `/openapi.json`.
