import type { EventStatus, OrderStatus, RefundStatus, ReservationStatus, TicketStatus } from "./types";

export const money = (value: string | number, currency = "RUB") =>
  new Intl.NumberFormat("ru-RU", {
    style: "currency",
    currency,
    maximumFractionDigits: 0,
  }).format(Number(value));

export const dateTime = (value: string, options?: Intl.DateTimeFormatOptions) =>
  new Intl.DateTimeFormat("ru-RU", {
    day: "numeric",
    month: "long",
    hour: "2-digit",
    minute: "2-digit",
    ...options,
  }).format(new Date(value));

export const shortDate = (value: string) =>
  new Intl.DateTimeFormat("ru-RU", { day: "2-digit", month: "short" }).format(new Date(value));

export const statusLabels: Record<EventStatus | OrderStatus | ReservationStatus | TicketStatus | RefundStatus, string> = {
  DRAFT: "Черновик",
  PUBLISHED: "Опубликовано",
  SALES_OPEN: "Продажи открыты",
  SALES_CLOSED: "Продажи закрыты",
  COMPLETED: "Завершено",
  PENDING_PAYMENT: "Ожидает оплаты",
  PAID: "Оплачен",
  PAYMENT_FAILED: "Ошибка оплаты",
  PARTIALLY_REFUNDED: "Частичный возврат",
  REFUNDED: "Возвращён",
  ACTIVE: "Активен",
  EXPIRED: "Истёк",
  CONVERTED_TO_ORDER: "Оформлен",
  USED: "Использован",
  CANCELLED: "Отменён",
  REQUESTED: "Запрошен",
  APPROVED: "Одобрен",
  REJECTED: "Отклонён",
  PROCESSING: "В обработке",
  FAILED: "Ошибка",
};

export const statusTone = (status: string) => {
  if (["SALES_OPEN", "PAID", "ACTIVE", "COMPLETED"].includes(status)) return "success";
  if (["DRAFT", "PENDING_PAYMENT", "REQUESTED", "PUBLISHED"].includes(status)) return "warning";
  if (["CANCELLED", "REFUNDED", "REJECTED", "FAILED", "PAYMENT_FAILED"].includes(status)) return "danger";
  return "neutral";
};

export const uniqueKey = (prefix: string) => `${prefix}-${crypto.randomUUID()}`;

export const categoryLabel = (category: string) => {
  const labels: Record<string, string> = {
    concert: "Концерт",
    theatre: "Театр",
    cinema: "Кино",
    sport: "Спорт",
    festival: "Фестиваль",
    lecture: "Лекция",
  };
  return labels[category.toLowerCase()] || category;
};

export const localInputValue = (date: Date) => {
  const offset = date.getTimezoneOffset() * 60_000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 16);
};
