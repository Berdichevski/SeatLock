import {
  Activity,
  BadgeCheck,
  BarChart3,
  CalendarPlus,
  Check,
  CircleDollarSign,
  DoorOpen,
  Edit3,
  Gauge,
  Plus,
  QrCode,
  ReceiptText,
  RefreshCcw,
  Send,
  Tag,
  Trash2,
  UsersRound,
  X,
} from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { api } from "../api";
import { PageHeader } from "../components/layout";
import { Button, EmptyState, Field, Modal, Spinner, StatusBadge, Tabs, useToast } from "../components/ui";
import { categoryLabel, dateTime, localInputValue, money } from "../lib";
import type { Analytics, EventItem, EventSeat, Hall, Order, Refund, Ticket, Venue } from "../types";

type OrganizerTab = "overview" | "events" | "orders" | "refunds" | "validator";
const defaultEventForm = () => {
  const starts = new Date(Date.now() + 7 * 86_400_000);
  const ends = new Date(starts.getTime() + 2 * 3_600_000);
  const salesStart = new Date();
  const salesEnd = new Date(starts.getTime() - 3_600_000);
  return { venue_id: "", hall_id: "", title: "", description: "", category: "concert", age_limit: "0", starts_at: localInputValue(starts), ends_at: localInputValue(ends), sales_start_at: localInputValue(salesStart), sales_end_at: localInputValue(salesEnd), base_price: "1500" };
};

export function OrganizerPage() {
  const toast = useToast();
  const [tab, setTab] = useState<OrganizerTab>("overview");
  const [loading, setLoading] = useState(true);
  const [events, setEvents] = useState<EventItem[]>([]);
  const [venues, setVenues] = useState<Venue[]>([]);
  const [halls, setHalls] = useState<Hall[]>([]);
  const [orders, setOrders] = useState<Order[]>([]);
  const [refunds, setRefunds] = useState<Refund[]>([]);
  const [reports, setReports] = useState<Analytics[]>([]);
  const [eventModal, setEventModal] = useState(false);
  const [editingEvent, setEditingEvent] = useState<EventItem | null>(null);
  const [eventForm, setEventForm] = useState(defaultEventForm());
  const [priceEvent, setPriceEvent] = useState<EventItem | null>(null);
  const [priceSeats, setPriceSeats] = useState<EventSeat[]>([]);
  const [priceValue, setPriceValue] = useState("");
  const [priceSection, setPriceSection] = useState("all");
  const [selectedAnalytics, setSelectedAnalytics] = useState<number | null>(null);
  const [ticketId, setTicketId] = useState("");
  const [validatedTicket, setValidatedTicket] = useState<Ticket | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      const [eventData, venueData, orderData, refundData, reportData] = await Promise.all([
        api<EventItem[]>("/organizer/events"), api<Venue[]>("/venues?page_size=100", { auth: false }), api<Order[]>("/organizer/orders"), api<Refund[]>("/organizer/refunds"), api<Analytics[]>("/organizer/reports"),
      ]);
      setEvents(eventData); setVenues(venueData); setOrders(orderData); setRefunds(refundData); setReports(reportData);
      if (!selectedAnalytics && reportData.length) setSelectedAnalytics(reportData[0].event_id);
    } catch (error) { toast.show(error instanceof Error ? error.message : "Не удалось загрузить панель", "error"); }
    finally { setLoading(false); }
  };
  useEffect(() => { load(); }, []);

  const loadHalls = async (venueId: string) => {
    setEventForm((current) => ({ ...current, venue_id: venueId, hall_id: "" }));
    setHalls(venueId ? await api<Hall[]>(`/venues/${venueId}/halls`, { auth: false }) : []);
  };
  const openCreate = () => { setEditingEvent(null); setEventForm(defaultEventForm()); setHalls([]); setEventModal(true); };
  const openEdit = async (item: EventItem) => {
    const hall = await api<Hall>(`/halls/${item.hall_id}`, { auth: false });
    const hallItems = await api<Hall[]>(`/venues/${hall.venue_id}/halls`, { auth: false }); setHalls(hallItems);
    setEditingEvent(item); setEventForm({ venue_id: String(hall.venue_id), hall_id: String(item.hall_id), title: item.title, description: item.description || "", category: item.category, age_limit: String(item.age_limit), starts_at: localInputValue(new Date(item.starts_at)), ends_at: localInputValue(new Date(item.ends_at)), sales_start_at: localInputValue(new Date(item.sales_start_at)), sales_end_at: localInputValue(new Date(item.sales_end_at)), base_price: "" }); setEventModal(true);
  };
  const saveEvent = async (formEvent: FormEvent) => {
    formEvent.preventDefault();
    const payload = { title: eventForm.title, description: eventForm.description || null, category: eventForm.category, age_limit: Number(eventForm.age_limit), starts_at: new Date(eventForm.starts_at).toISOString(), ends_at: new Date(eventForm.ends_at).toISOString(), sales_start_at: new Date(eventForm.sales_start_at).toISOString(), sales_end_at: new Date(eventForm.sales_end_at).toISOString() };
    try {
      if (editingEvent) await api(`/events/${editingEvent.id}`, { method: "PATCH", body: payload });
      else await api("/events", { method: "POST", body: { ...payload, hall_id: Number(eventForm.hall_id), base_price: Number(eventForm.base_price) } });
      toast.show(editingEvent ? "Черновик обновлён" : "Мероприятие создано"); setEventModal(false); await load();
    } catch (error) { toast.show(error instanceof Error ? error.message : "Не удалось сохранить", "error"); }
  };
  const transition = async (event: EventItem, action: string) => {
    try { await api(`/events/${event.id}/${action}`, { method: "POST" }); toast.show("Статус мероприятия обновлён"); await load(); }
    catch (error) { toast.show(error instanceof Error ? error.message : "Переход недоступен", "error"); }
  };
  const deleteEvent = async (event: EventItem) => {
    if (!window.confirm(`Удалить черновик «${event.title}»?`)) return;
    try { await api(`/events/${event.id}`, { method: "DELETE" }); toast.show("Черновик удалён"); await load(); }
    catch (error) { toast.show(error instanceof Error ? error.message : "Не удалось удалить", "error"); }
  };
  const openPricing = async (event: EventItem) => { setPriceEvent(event); setPriceSeats(await api<EventSeat[]>(`/events/${event.id}/seats?page_size=1000`)); setPriceValue(""); setPriceSection("all"); };
  const savePrices = async (formEvent: FormEvent) => {
    formEvent.preventDefault(); if (!priceEvent) return;
    const target = priceSeats.filter((seat) => seat.status === "AVAILABLE" && (priceSection === "all" || seat.section === priceSection));
    try { await api(`/events/${priceEvent.id}/seats/prices`, { method: "POST", body: { prices: target.map((seat) => ({ seat_id: seat.seat_id, price: Number(priceValue) })) } }); toast.show(`Цена обновлена для ${target.length} мест`); setPriceEvent(null); }
    catch (error) { toast.show(error instanceof Error ? error.message : "Не удалось обновить цены", "error"); }
  };
  const processRefund = async (refund: Refund, action: "approve" | "reject") => {
    try { await api(`/refunds/${refund.id}/${action}`, { method: "POST" }); toast.show(action === "approve" ? "Возврат выполнен, места снова в продаже" : "Возврат отклонён"); await load(); }
    catch (error) { toast.show(error instanceof Error ? error.message : "Не удалось обработать возврат", "error"); }
  };
  const validate = async (formEvent: FormEvent) => {
    formEvent.preventDefault(); setValidatedTicket(null);
    try { const ticket = await api<Ticket>(`/tickets/${ticketId.trim()}/validate`, { method: "POST" }); setValidatedTicket(ticket); toast.show("Билет действителен и погашен"); }
    catch (error) { toast.show(error instanceof Error ? error.message : "Билет не прошёл проверку", "error"); }
  };

  const analytics = reports.find((item) => item.event_id === selectedAnalytics);
  const eventNames = Object.fromEntries(events.map((event) => [event.id, event.title]));
  const requestedRefunds = refunds.filter((item) => item.status === "REQUESTED");
  const revenue = reports.reduce((sum, item) => sum + Number(item.revenue), 0);
  const sold = reports.reduce((sum, item) => sum + item.sold_tickets, 0);
  if (loading) return <div className="container page-space"><Spinner label="Собираем данные организатора" /></div>;

  return (
    <div className="dashboard-page organizer-page"><div className="container page-space">
      <PageHeader eyebrow="Рабочее пространство" title="Управление событиями" text="Публикуйте мероприятия, следите за продажами и работайте с гостями." actions={<Button icon={Plus} onClick={openCreate}>Создать мероприятие</Button>} />
      <Tabs active={tab} onChange={(id) => setTab(id as OrganizerTab)} items={[{ id: "overview", label: "Обзор" }, { id: "events", label: "Мероприятия", count: events.length }, { id: "orders", label: "Заказы", count: orders.length }, { id: "refunds", label: "Возвраты", count: requestedRefunds.length }, { id: "validator", label: "Проверка билета" }]} />

      {tab === "overview" && <div className="dashboard-content"><div className="stat-grid stat-grid--four"><article><span><CircleDollarSign /> Выручка</span><strong>{money(revenue)}</strong><small>По оплаченным заказам</small></article><article><span><TicketIcon /> Продано билетов</span><strong>{sold}</strong><small>Все мероприятия</small></article><article><span><Gauge /> Средняя загрузка</span><strong>{reports.length ? Math.round(reports.reduce((sum, item) => sum + item.occupancy_percent, 0) / reports.length) : 0}%</strong><small>По активным событиям</small></article><article><span><RefreshCcw /> Ждут решения</span><strong>{requestedRefunds.length}</strong><small>Запросов на возврат</small></article></div><section className="analytics-panel"><div className="section-heading"><div><span className="eyebrow">Аналитика</span><h2>Динамика мероприятия</h2></div><select value={selectedAnalytics || ""} onChange={(event) => setSelectedAnalytics(Number(event.target.value))}>{reports.map((item) => <option key={item.event_id} value={item.event_id}>{eventNames[item.event_id] || `Событие #${item.event_id}`}</option>)}</select></div>{analytics ? <div className="analytics-grid"><div className="occupancy-donut" style={{ "--value": `${analytics.occupancy_percent * 3.6}deg` } as React.CSSProperties}><div><strong>{analytics.occupancy_percent}%</strong><span>заполнено</span></div></div><div className="metric-bars"><MetricBar label="Продано" value={analytics.sold_tickets} max={analytics.total_seats} /><MetricBar label="Свободно" value={analytics.available_seats} max={analytics.total_seats} /><MetricBar label="Конверсия" value={analytics.conversion_percent} max={100} suffix="%" /></div><div className="analytics-facts"><span>Выручка<strong>{money(analytics.revenue)}</strong></span><span>Средний билет<strong>{money(analytics.average_ticket_price)}</strong></span><span>Активные брони<strong>{analytics.active_reservations}</strong></span></div></div> : <EmptyState title="Пока нет аналитики" text="Создайте мероприятие, чтобы увидеть показатели." />}</section><section><div className="section-heading"><div><span className="eyebrow">Ближайшие</span><h2>Мероприятия</h2></div><button className="text-button" onClick={() => setTab("events")}>Управлять всеми</button></div><EventManagementList events={events.slice(0, 4)} onTransition={transition} onEdit={openEdit} onDelete={deleteEvent} onPricing={openPricing} /></section></div>}

      {tab === "events" && <div className="dashboard-content"><div className="section-heading"><div><span className="eyebrow">Полный цикл</span><h2>Ваши мероприятия</h2></div><Button variant="secondary" icon={CalendarPlus} onClick={openCreate}>Новое событие</Button></div><EventManagementList events={events} onTransition={transition} onEdit={openEdit} onDelete={deleteEvent} onPricing={openPricing} /></div>}

      {tab === "orders" && <div className="dashboard-content"><div className="section-heading"><div><span className="eyebrow">Продажи</span><h2>Заказы покупателей</h2></div></div>{orders.length ? <div className="data-table-wrap"><table className="data-table"><thead><tr><th>Заказ</th><th>Мероприятие</th><th>Дата</th><th>Билеты</th><th>Сумма</th><th>Статус</th></tr></thead><tbody>{orders.map((order) => <tr key={order.id}><td className="mono">{order.id.slice(0, 8)}</td><td>{eventNames[order.event_id] || `#${order.event_id}`}</td><td>{dateTime(order.created_at)}</td><td>{order.tickets.length}</td><td><strong>{money(order.total_amount)}</strong></td><td><StatusBadge status={order.status} /></td></tr>)}</tbody></table></div> : <EmptyState title="Заказов ещё нет" text="Они появятся после первых бронирований." />}</div>}

      {tab === "refunds" && <div className="dashboard-content"><div className="section-heading"><div><span className="eyebrow">Запросы покупателей</span><h2>Возвраты</h2></div></div>{refunds.length ? <div className="list-stack">{refunds.map((refund) => <article className="management-refund" key={refund.id}><div className="order-icon"><RefreshCcw /></div><div><span className="eyebrow">Заказ {refund.order_id.slice(0, 8)}</span><h3>{money(refund.amount)}</h3><p>{refund.reason}</p><small>{dateTime(refund.created_at)}</small></div><StatusBadge status={refund.status} /><div className="row-actions">{refund.status === "REQUESTED" && <><Button size="sm" icon={Check} onClick={() => processRefund(refund, "approve")}>Одобрить</Button><Button size="sm" variant="secondary" icon={X} onClick={() => processRefund(refund, "reject")}>Отклонить</Button></>}</div></article>)}</div> : <EmptyState title="Запросов на возврат нет" text="Новые обращения появятся здесь." />}</div>}

      {tab === "validator" && <div className="dashboard-content validator-layout"><section><span className="eyebrow">Контроль входа</span><h2>Проверить билет</h2><p>Введите UUID билета из личного кабинета покупателя. После успешной проверки билет станет использованным.</p><form onSubmit={validate} className="validator-form"><Field label="ID электронного билета"><div className="input-with-icon"><QrCode /><input required value={ticketId} onChange={(event) => setTicketId(event.target.value)} placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx" /></div></Field><Button type="submit" icon={BadgeCheck}>Проверить и погасить</Button></form></section><aside className={validatedTicket ? "validation-result validation-result--success" : "validation-result"}>{validatedTicket ? <><BadgeCheck size={42} /><span className="eyebrow">Билет действителен</span><h3>{validatedTicket.ticket_number}</h3><StatusBadge status={validatedTicket.status} /></> : <><QrCode size={42} /><h3>Результат проверки</h3><p>Данные действительного билета появятся здесь.</p></>}</aside></div>}
    </div>

    <Modal open={eventModal} onClose={() => setEventModal(false)} title={editingEvent ? "Редактировать черновик" : "Новое мероприятие"} eyebrow="Конструктор события" wide><form className="modal-form" onSubmit={saveEvent}><div className="form-grid"><Field label="Площадка"><select required value={eventForm.venue_id} disabled={Boolean(editingEvent)} onChange={(event) => loadHalls(event.target.value)}><option value="">Выберите площадку</option>{venues.map((venue) => <option key={venue.id} value={venue.id}>{venue.name} · {venue.city}</option>)}</select></Field><Field label="Зал"><select required value={eventForm.hall_id} disabled={Boolean(editingEvent)} onChange={(event) => setEventForm({ ...eventForm, hall_id: event.target.value })}><option value="">Выберите зал</option>{halls.map((hall) => <option key={hall.id} value={hall.id}>{hall.name} · {hall.capacity} мест</option>)}</select></Field></div><Field label="Название"><input required value={eventForm.title} onChange={(event) => setEventForm({ ...eventForm, title: event.target.value })} placeholder="Например: Симфония нового света" /></Field><Field label="Описание"><textarea rows={3} value={eventForm.description} onChange={(event) => setEventForm({ ...eventForm, description: event.target.value })} /></Field><div className="form-grid form-grid--three"><Field label="Категория"><select value={eventForm.category} onChange={(event) => setEventForm({ ...eventForm, category: event.target.value })}><option value="concert">Концерт</option><option value="theatre">Театр</option><option value="cinema">Кино</option><option value="sport">Спорт</option><option value="festival">Фестиваль</option><option value="lecture">Лекция</option></select></Field><Field label="Возраст"><input type="number" min="0" max="21" value={eventForm.age_limit} onChange={(event) => setEventForm({ ...eventForm, age_limit: event.target.value })} /></Field>{!editingEvent && <Field label="Базовая цена"><input type="number" min="0" required value={eventForm.base_price} onChange={(event) => setEventForm({ ...eventForm, base_price: event.target.value })} /></Field>}</div><div className="form-grid"><Field label="Начало события"><input type="datetime-local" required value={eventForm.starts_at} onChange={(event) => setEventForm({ ...eventForm, starts_at: event.target.value })} /></Field><Field label="Окончание события"><input type="datetime-local" required value={eventForm.ends_at} onChange={(event) => setEventForm({ ...eventForm, ends_at: event.target.value })} /></Field><Field label="Старт продаж"><input type="datetime-local" required value={eventForm.sales_start_at} onChange={(event) => setEventForm({ ...eventForm, sales_start_at: event.target.value })} /></Field><Field label="Завершение продаж"><input type="datetime-local" required value={eventForm.sales_end_at} onChange={(event) => setEventForm({ ...eventForm, sales_end_at: event.target.value })} /></Field></div><div className="modal-actions"><Button type="button" variant="ghost" onClick={() => setEventModal(false)}>Отмена</Button><Button type="submit" icon={Send}>{editingEvent ? "Сохранить" : "Создать черновик"}</Button></div></form></Modal>

    <Modal open={Boolean(priceEvent)} onClose={() => setPriceEvent(null)} title="Массовое назначение цены" eyebrow={priceEvent?.title}><form className="modal-form" onSubmit={savePrices}><p>Цена изменится только у свободных мест выбранного сектора.</p><Field label="Сектор"><select value={priceSection} onChange={(event) => setPriceSection(event.target.value)}><option value="all">Все сектора</option>{[...new Set(priceSeats.map((seat) => seat.section))].map((section) => <option key={section}>{section}</option>)}</select></Field><Field label="Новая цена"><input type="number" min="0" required value={priceValue} onChange={(event) => setPriceValue(event.target.value)} placeholder="2500" /></Field><Button type="submit" icon={Tag}>Назначить цену</Button></form></Modal>
    </div>
  );
}

function MetricBar({ label, value, max, suffix = "" }: { label: string; value: number; max: number; suffix?: string }) { const percent = max ? Math.min(100, value / max * 100) : 0; return <div><span>{label}<b>{value}{suffix}</b></span><i><em style={{ width: `${percent}%` }} /></i></div>; }

function EventManagementList({ events, onTransition, onEdit, onDelete, onPricing }: { events: EventItem[]; onTransition: (event: EventItem, action: string) => void; onEdit: (event: EventItem) => void; onDelete: (event: EventItem) => void; onPricing: (event: EventItem) => void }) {
  if (!events.length) return <EmptyState title="Мероприятий пока нет" text="Создайте первое событие и выберите зал." />;
  return <div className="list-stack">{events.map((event) => <article className="event-management-row" key={event.id}><div className="event-date"><strong>{new Date(event.starts_at).getDate()}</strong><span>{new Intl.DateTimeFormat("ru-RU", { month: "short" }).format(new Date(event.starts_at))}</span></div><div><span className="eyebrow">{categoryLabel(event.category)}</span><h3>{event.title}</h3><p>{dateTime(event.starts_at, { weekday: "long", year: "numeric" })}</p></div><StatusBadge status={event.status} /><div className="row-actions">{event.status === "DRAFT" && <><Button size="sm" icon={Send} onClick={() => onTransition(event, "publish")}>Опубликовать</Button><Button variant="ghost" size="icon" icon={Edit3} onClick={() => onEdit(event)} title="Редактировать" aria-label="Редактировать" /><Button variant="ghost" size="icon" icon={Trash2} onClick={() => onDelete(event)} title="Удалить" aria-label="Удалить" /></>}{event.status === "PUBLISHED" && <Button size="sm" icon={DoorOpen} onClick={() => onTransition(event, "open-sales")}>Открыть продажи</Button>}{event.status === "SALES_OPEN" && <Button size="sm" variant="secondary" onClick={() => onTransition(event, "close-sales")}>Закрыть продажи</Button>}{event.status === "SALES_CLOSED" && <Button size="sm" onClick={() => onTransition(event, "open-sales")}>Возобновить</Button>}{!["CANCELLED", "COMPLETED"].includes(event.status) && <Button variant="ghost" size="icon" icon={Tag} onClick={() => onPricing(event)} title="Цены" aria-label="Управление ценами" />}{!["DRAFT", "CANCELLED", "COMPLETED"].includes(event.status) && <Button variant="ghost" size="icon" icon={X} onClick={() => onTransition(event, "cancel")} title="Отменить мероприятие" aria-label="Отменить мероприятие" />}</div></article>)}</div>;
}

function TicketIcon() { return <ReceiptText />; }
