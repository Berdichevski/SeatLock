import {
  CalendarClock,
  ChevronRight,
  Download,
  ReceiptText,
  RefreshCcw,
  Save,
  Ticket as TicketIcon,
  UserRound,
  WalletCards,
  XCircle,
} from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { api, apiText } from "../api";
import { useAuth } from "../auth";
import { PageHeader } from "../components/layout";
import { Button, EmptyState, Field, Modal, Spinner, StatusBadge, Tabs, useToast } from "../components/ui";
import { dateTime, money, uniqueKey } from "../lib";
import type { EventItem, Order, Refund, Reservation, Ticket } from "../types";

type Tab = "overview" | "reservations" | "orders" | "tickets" | "refunds" | "profile";

export function AccountPage() {
  const { user, refreshUser } = useAuth();
  const toast = useToast();
  const [tab, setTab] = useState<Tab>("overview");
  const [loading, setLoading] = useState(true);
  const [reservations, setReservations] = useState<Reservation[]>([]);
  const [orders, setOrders] = useState<Order[]>([]);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [refunds, setRefunds] = useState<Refund[]>([]);
  const [events, setEvents] = useState<Record<number, EventItem>>({});
  const [refundOrder, setRefundOrder] = useState<Order | null>(null);
  const [refundReason, setRefundReason] = useState("");
  const [profile, setProfile] = useState({ first_name: user?.first_name || "", last_name: user?.last_name || "" });

  const load = async () => {
    setLoading(true);
    try {
      const [reservationData, orderData, ticketData, refundData] = await Promise.all([
        api<Reservation[]>("/users/me/reservations"),
        api<Order[]>("/users/me/orders"),
        api<Ticket[]>("/users/me/tickets"),
        api<Refund[]>("/users/me/refunds"),
      ]);
      setReservations(reservationData); setOrders(orderData); setTickets(ticketData); setRefunds(refundData);
      const ids = [...new Set([...reservationData.map((item) => item.event_id), ...orderData.map((item) => item.event_id)])];
      const loaded = await Promise.all(ids.map((id) => api<EventItem>(`/events/${id}`, { auth: false }).catch(() => null)));
      setEvents(Object.fromEntries(loaded.filter(Boolean).map((event) => [(event as EventItem).id, event])) as Record<number, EventItem>);
    } catch (error) { toast.show(error instanceof Error ? error.message : "Не удалось загрузить кабинет", "error"); }
    finally { setLoading(false); }
  };
  useEffect(() => { load(); }, []);

  const activeReservation = reservations.find((item) => item.status === "ACTIVE");
  const paidOrders = orders.filter((item) => item.status === "PAID");
  const activeTickets = tickets.filter((item) => item.status === "ACTIVE");
  const spent = paidOrders.reduce((sum, item) => sum + Number(item.total_amount), 0);
  const orderRefunds = useMemo(() => new Set(refunds.map((item) => item.order_id)), [refunds]);

  const cancelReservation = async (id: string) => {
    try { await api(`/reservations/${id}`, { method: "DELETE" }); toast.show("Бронь отменена, места снова свободны"); await load(); }
    catch (error) { toast.show(error instanceof Error ? error.message : "Не удалось отменить бронь", "error"); }
  };
  const cancelOrder = async (id: string) => {
    try { await api(`/orders/${id}/cancel`, { method: "POST", headers: { "Idempotency-Key": uniqueKey("cancel") } }); toast.show("Заказ отменён"); await load(); }
    catch (error) { toast.show(error instanceof Error ? error.message : "Не удалось отменить заказ", "error"); }
  };
  const submitRefund = async (event: FormEvent) => {
    event.preventDefault(); if (!refundOrder) return;
    try { await api<Refund>("/refunds", { method: "POST", headers: { "Idempotency-Key": uniqueKey("refund") }, body: { order_id: refundOrder.id, reason: refundReason } }); toast.show("Запрос на возврат передан организатору"); setRefundOrder(null); setRefundReason(""); await load(); }
    catch (error) { toast.show(error instanceof Error ? error.message : "Возврат недоступен", "error"); }
  };
  const downloadTicket = async (ticket: Ticket) => {
    try {
      const content = await apiText(`/tickets/${ticket.id}/download`);
      const url = URL.createObjectURL(new Blob([content], { type: "text/plain;charset=utf-8" }));
      const anchor = document.createElement("a"); anchor.href = url; anchor.download = `${ticket.ticket_number}.txt`; anchor.click(); URL.revokeObjectURL(url);
    } catch (error) { toast.show(error instanceof Error ? error.message : "Не удалось скачать билет", "error"); }
  };
  const saveProfile = async (event: FormEvent) => {
    event.preventDefault();
    try { await api("/users/me", { method: "PATCH", body: profile }); await refreshUser(); toast.show("Профиль обновлён"); }
    catch (error) { toast.show(error instanceof Error ? error.message : "Не удалось сохранить", "error"); }
  };

  if (loading) return <div className="container page-space"><Spinner label="Загружаем личный кабинет" /></div>;

  return (
    <div className="dashboard-page">
      <div className="container page-space">
        <PageHeader eyebrow="Личный кабинет" title={`${user?.first_name}, ваши впечатления здесь`} text="Управляйте бронями, заказами и электронными билетами в одном месте." />
        <Tabs active={tab} onChange={(id) => setTab(id as Tab)} items={[{ id: "overview", label: "Обзор" }, { id: "reservations", label: "Брони", count: reservations.length }, { id: "orders", label: "Заказы", count: orders.length }, { id: "tickets", label: "Билеты", count: tickets.length }, { id: "refunds", label: "Возвраты", count: refunds.length }, { id: "profile", label: "Профиль" }]} />

        {tab === "overview" && <div className="dashboard-content"><div className="stat-grid"><article><span><CalendarClock /> Активная бронь</span><strong>{activeReservation ? "1" : "0"}</strong><small>{activeReservation ? `до ${dateTime(activeReservation.expires_at)}` : "Можно выбрать новое событие"}</small></article><article><span><TicketIcon /> Активные билеты</span><strong>{activeTickets.length}</strong><small>Готовы к предъявлению</small></article><article><span><WalletCards /> Оплачено</span><strong>{money(spent)}</strong><small>За всё время</small></article></div>{activeReservation && <section className="focus-card"><div><span className="eyebrow">Продолжить оформление</span><h2>{events[activeReservation.event_id]?.title || `Событие #${activeReservation.event_id}`}</h2><p>{activeReservation.items.length} мест · {money(activeReservation.total_amount)}</p></div><Link to={`/checkout/${activeReservation.id}`} className="button button--primary button--md">Перейти к оплате <ChevronRight size={18} /></Link></section>}<section><div className="section-heading"><div><span className="eyebrow">Последние покупки</span><h2>Заказы</h2></div><button className="text-button" onClick={() => setTab("orders")}>Смотреть все</button></div><OrderList orders={orders.slice(0, 3)} events={events} onCancel={cancelOrder} onRefund={(order) => { setRefundOrder(order); setRefundReason(""); }} refundIds={orderRefunds} /></section></div>}

        {tab === "reservations" && <div className="dashboard-content"><div className="section-heading"><div><span className="eyebrow">Временное удержание</span><h2>Мои бронирования</h2></div><Link className="button button--secondary button--sm" to="/">Найти событие</Link></div>{reservations.length ? <div className="list-stack">{reservations.map((item) => <article className="reservation-row" key={item.id}><div className="date-tile"><strong>{item.items.length}</strong><span>мест</span></div><div><h3>{events[item.event_id]?.title || `Событие #${item.event_id}`}</h3><p>{item.items.map((seat) => `${seat.section}, ${seat.row}/${seat.number}`).join(" · ")}</p><small>Создано {dateTime(item.created_at)}</small></div><StatusBadge status={item.status} /><strong>{money(item.total_amount)}</strong><div className="row-actions">{item.status === "ACTIVE" && <><Link to={`/checkout/${item.id}`} className="button button--primary button--sm">Оформить</Link><Button variant="ghost" size="icon" icon={XCircle} title="Отменить бронь" aria-label="Отменить бронь" onClick={() => cancelReservation(item.id)} /></>}</div></article>)}</div> : <EmptyState title="Бронирований пока нет" text="Выберите событие и отметьте места на схеме зала." />}</div>}

        {tab === "orders" && <div className="dashboard-content"><div className="section-heading"><div><span className="eyebrow">История покупок</span><h2>Заказы</h2></div></div><OrderList orders={orders} events={events} onCancel={cancelOrder} onRefund={(order) => { setRefundOrder(order); setRefundReason(""); }} refundIds={orderRefunds} /></div>}

        {tab === "tickets" && <div className="dashboard-content"><div className="section-heading"><div><span className="eyebrow">Вход на событие</span><h2>Электронные билеты</h2></div></div>{tickets.length ? <div className="tickets-grid">{tickets.map((ticket) => <article className="ticket-card" key={ticket.id}><div className="ticket-card__side"><TicketIcon /><span>SeatLock</span></div><div className="ticket-card__body"><StatusBadge status={ticket.status} /><span className="eyebrow">Электронный билет</span><h3>{ticket.ticket_number}</h3><p>Выпущен {dateTime(ticket.issued_at)}</p><div className="qr-placeholder">{ticket.qr_token.slice(0, 16).match(/.{1,4}/g)?.map((chunk, index) => <i key={index} style={{ opacity: 0.35 + Number.parseInt(chunk[0], 16) / 24 }} />)}</div><Button variant="secondary" size="sm" icon={Download} onClick={() => downloadTicket(ticket)}>Скачать</Button></div></article>)}</div> : <EmptyState title="Билетов пока нет" text="После успешной оплаты билет появится здесь автоматически." />}</div>}

        {tab === "refunds" && <div className="dashboard-content"><div className="section-heading"><div><span className="eyebrow">Статусы обращений</span><h2>Возвраты</h2></div></div>{refunds.length ? <div className="list-stack">{refunds.map((item) => <article className="refund-row" key={item.id}><RefreshCcw /><div><h3>{money(item.amount)}</h3><p>{item.reason}</p><small>{dateTime(item.created_at)}</small></div><StatusBadge status={item.status} /></article>)}</div> : <EmptyState title="Возвратов нет" text="Запрос можно создать для оплаченного и неиспользованного билета до начала события." />}</div>}

        {tab === "profile" && <div className="dashboard-content profile-layout"><section className="profile-summary"><div className="profile-avatar"><UserRound /></div><h2>{user?.first_name} {user?.last_name}</h2><p>{user?.email}</p><StatusBadge status={user?.is_verified ? "COMPLETED" : "PUBLISHED"} /></section><form className="panel-form" onSubmit={saveProfile}><span className="eyebrow">Личные данные</span><h2>Профиль</h2><div className="form-grid"><Field label="Имя"><input value={profile.first_name} onChange={(event) => setProfile({ ...profile, first_name: event.target.value })} required /></Field><Field label="Фамилия"><input value={profile.last_name} onChange={(event) => setProfile({ ...profile, last_name: event.target.value })} required /></Field></div><Field label="Email"><input value={user?.email || ""} disabled /></Field><Button type="submit" icon={Save}>Сохранить изменения</Button></form></div>}
      </div>

      <Modal open={Boolean(refundOrder)} onClose={() => setRefundOrder(null)} title="Запросить возврат" eyebrow="Возврат билетов">
        <form className="modal-form" onSubmit={submitRefund}><p>Заказ на <strong>{refundOrder ? money(refundOrder.total_amount) : ""}</strong>. После одобрения билеты будут аннулированы, а места вернутся в продажу.</p><Field label="Причина возврата"><textarea minLength={3} maxLength={500} required rows={4} value={refundReason} onChange={(event) => setRefundReason(event.target.value)} placeholder="Например: изменились планы" /></Field><Button type="submit" icon={ReceiptText}>Отправить запрос</Button></form>
      </Modal>
    </div>
  );
}

function OrderList({ orders, events, onCancel, onRefund, refundIds }: { orders: Order[]; events: Record<number, EventItem>; onCancel: (id: string) => void; onRefund: (order: Order) => void; refundIds: Set<string> }) {
  if (!orders.length) return <EmptyState title="Заказов пока нет" text="Оплаченные и отменённые заказы будут собраны здесь." />;
  return <div className="list-stack">{orders.map((order) => <article className="order-row" key={order.id}><div className="order-icon"><ReceiptText /></div><div><span className="eyebrow">Заказ {order.id.slice(0, 8)}</span><h3>{events[order.event_id]?.title || `Событие #${order.event_id}`}</h3><p>{order.items.length} мест · {dateTime(order.created_at)}</p></div><StatusBadge status={order.status} /><strong>{money(order.total_amount, order.currency)}</strong><div className="row-actions">{["PENDING_PAYMENT", "PAYMENT_FAILED"].includes(order.status) && <><Link to={`/checkout/${order.reservation_id}`} className="button button--primary button--sm">Оплатить</Link><Button variant="ghost" size="icon" icon={XCircle} onClick={() => onCancel(order.id)} title="Отменить заказ" aria-label="Отменить заказ" /></>}{order.status === "PAID" && !refundIds.has(order.id) && <Button variant="secondary" size="sm" icon={RefreshCcw} onClick={() => onRefund(order)}>Вернуть</Button>}</div></article>)}</div>;
}
