import { ArrowLeft, CheckCircle2, Clock3, CreditCard, ShieldCheck, Ticket } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import { Button, EmptyState, Spinner, StatusBadge, useToast } from "../components/ui";
import { dateTime, money, uniqueKey } from "../lib";
import type { EventItem, Order, Reservation } from "../types";

export function CheckoutPage() {
  const { reservationId } = useParams();
  const navigate = useNavigate();
  const toast = useToast();
  const [reservation, setReservation] = useState<Reservation | null>(null);
  const [event, setEvent] = useState<EventItem | null>(null);
  const [order, setOrder] = useState<Order | null>(null);
  const [loading, setLoading] = useState(true);
  const [processing, setProcessing] = useState(false);
  const [seconds, setSeconds] = useState(0);

  useEffect(() => {
    if (!reservationId) return;
    Promise.all([api<Reservation>(`/reservations/${reservationId}`), api<Order[]>("/users/me/orders")])
      .then(async ([reservationData, orders]) => {
        setReservation(reservationData);
        setOrder(orders.find((item) => item.reservation_id === reservationData.id) || null);
        setEvent(await api<EventItem>(`/events/${reservationData.event_id}`, { auth: false }));
      })
      .catch((error) => toast.show(error instanceof Error ? error.message : "Бронь не найдена", "error"))
      .finally(() => setLoading(false));
  }, [reservationId]);

  useEffect(() => {
    if (!reservation) return;
    const update = () => setSeconds(Math.max(0, Math.floor((new Date(reservation.expires_at).getTime() - Date.now()) / 1000)));
    update(); const timer = window.setInterval(update, 1000); return () => window.clearInterval(timer);
  }, [reservation]);

  const countdown = useMemo(() => `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`, [seconds]);
  const createOrder = async () => {
    if (!reservation) return null;
    const storageKey = `seatlock.order-key.${reservation.id}`;
    let key = localStorage.getItem(storageKey);
    if (!key) { key = uniqueKey("order"); localStorage.setItem(storageKey, key); }
    const created = await api<Order>("/orders", { method: "POST", headers: { "Idempotency-Key": key }, body: { reservation_id: reservation.id, currency: "RUB" } });
    setOrder(created); return created;
  };
  const pay = async () => {
    setProcessing(true);
    try {
      const currentOrder = order || (await createOrder()); if (!currentOrder) return;
      const storageKey = `seatlock.payment-key.${currentOrder.id}`;
      let key = localStorage.getItem(storageKey);
      if (!key) { key = uniqueKey("payment"); localStorage.setItem(storageKey, key); }
      const paid = await api<Order>(`/orders/${currentOrder.id}/pay`, { method: "POST", headers: { "Idempotency-Key": key }, body: { outcome: "success" } });
      setOrder(paid); toast.show("Оплата прошла, билеты готовы");
    } catch (error) { toast.show(error instanceof Error ? error.message : "Оплата не прошла", "error"); }
    finally { setProcessing(false); }
  };
  const cancel = async () => {
    if (!reservation) return;
    try { await api(`/reservations/${reservation.id}`, { method: "DELETE" }); toast.show("Бронь отменена"); navigate("/account"); }
    catch (error) { toast.show(error instanceof Error ? error.message : "Не удалось отменить бронь", "error"); }
  };

  if (loading) return <div className="container page-space"><Spinner label="Проверяем бронь" /></div>;
  if (!reservation) return <div className="container page-space"><EmptyState title="Бронь не найдена" text="Возможно, она уже была отменена." action={<Link to="/account" className="button button--primary button--sm">В личный кабинет</Link>} /></div>;
  if (order?.status === "PAID") return <div className="container checkout-success"><CheckCircle2 size={50} /><span className="eyebrow">Оплата завершена</span><h1>Ваши билеты готовы</h1><p>{event?.title}. Мы также отправили подтверждение на email.</p><div className="ticket-stubs">{order.tickets.map((item) => <div key={item.id}><Ticket /><span>Электронный билет</span><strong>{item.ticket_number}</strong><StatusBadge status={item.status} /></div>)}</div><Link to="/account" className="button button--primary button--lg">Открыть мои билеты</Link></div>;

  return (
    <div className="container checkout-page page-space">
      <Link to={`/events/${reservation.event_id}`} className="back-link"><ArrowLeft size={17} /> Вернуться к схеме</Link>
      <div className="checkout-header"><div><span className="eyebrow">Оформление заказа</span><h1>{event?.title || "Ваш заказ"}</h1><p>{event ? dateTime(event.starts_at, { weekday: "long", year: "numeric" }) : ""}</p></div><div className={seconds < 120 ? "countdown countdown--urgent" : "countdown"}><Clock3 /><span>Места закреплены ещё</span><strong>{countdown}</strong></div></div>
      <div className="checkout-grid"><section className="checkout-card"><h2>Ваши места</h2><div className="checkout-seats">{reservation.items.map((item) => <div key={item.event_seat_id}><span>{item.section}</span><b>Ряд {item.row}, место {item.number}</b><strong>{money(item.price)}</strong></div>)}</div><div className="checkout-total"><span>Итого к оплате</span><strong>{money(reservation.total_amount)}</strong></div></section><aside className="payment-card"><div className="payment-card__icon"><CreditCard /></div><h2>Тестовая оплата</h2><p>Банковские данные не запрашиваются. Нажатие кнопки имитирует успешный ответ платёжного провайдера.</p><div className="secure-note"><ShieldCheck size={18} /> Идемпотентная и транзакционная операция</div><Button size="lg" onClick={pay} disabled={processing || seconds <= 0}>{processing ? "Проводим оплату…" : `Оплатить ${money(reservation.total_amount)}`}</Button><button className="text-button" onClick={cancel}>Отменить бронь</button></aside></div>
    </div>
  );
}
