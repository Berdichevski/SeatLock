import { ArrowLeft, CalendarDays, Clock3, MapPin, Sparkles, Ticket, UsersRound } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, ApiError } from "../api";
import { useAuth } from "../auth";
import { SeatMap } from "../components/seat-map";
import { Button, EmptyState, Spinner, useToast } from "../components/ui";
import { categoryLabel, dateTime, money } from "../lib";
import type { EventItem, EventSeat, Hall, Reservation, Venue } from "../types";

export function EventPage() {
  const { eventId } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const toast = useToast();
  const [event, setEvent] = useState<EventItem | null>(null);
  const [hall, setHall] = useState<Hall | null>(null);
  const [venue, setVenue] = useState<Venue | null>(null);
  const [seats, setSeats] = useState<EventSeat[]>([]);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [smartCount, setSmartCount] = useState(2);
  const [maxPrice, setMaxPrice] = useState("");

  const load = async () => {
    if (!eventId) return;
    setLoading(true);
    try {
      const [eventData, seatData] = await Promise.all([
        api<EventItem>(`/events/${eventId}`, { auth: false }),
        api<EventSeat[]>(`/events/${eventId}/seats?page_size=1000`, { auth: false }),
      ]);
      const hallData = await api<Hall>(`/halls/${eventData.hall_id}`, { auth: false });
      const venueData = await api<Venue>(`/venues/${hallData.venue_id}`, { auth: false });
      setEvent(eventData); setSeats(seatData); setHall(hallData); setVenue(venueData);
    } catch (error) {
      toast.show(error instanceof Error ? error.message : "Событие не найдено", "error");
    } finally { setLoading(false); }
  };

  useEffect(() => { load(); }, [eventId]);

  const selectedSeats = useMemo(() => seats.filter((seat) => selected.has(seat.seat_id)), [seats, selected]);
  const total = selectedSeats.reduce((sum, seat) => sum + Number(seat.price), 0);
  const toggle = (seat: EventSeat) => setSelected((current) => {
    const next = new Set(current);
    if (next.has(seat.seat_id)) next.delete(seat.seat_id);
    else if (next.size < 10) next.add(seat.seat_id);
    else toast.show("В одной брони можно выбрать до 10 мест", "error");
    return next;
  });

  const smartSearch = async () => {
    if (!event) return;
    try {
      const result = await api<{ seats: EventSeat[] }>(`/events/${event.id}/seats/search`, {
        method: "POST",
        auth: false,
        body: { count: smartCount, preferences: { adjacent: true, closer_to_center: true, maximum_price_per_seat: maxPrice ? Number(maxPrice) : null } },
      });
      setSelected(new Set(result.seats.map((seat) => seat.seat_id)));
      toast.show("Нашли лучший вариант рядом");
    } catch (error) { toast.show(error instanceof Error ? error.message : "Не нашли подходящие места", "error"); }
  };

  const reserve = async () => {
    if (!event || !selected.size) return;
    if (!user) {
      navigate(`/login?next=${encodeURIComponent(`/events/${event.id}`)}`);
      return;
    }
    setSubmitting(true);
    try {
      const reservation = await api<Reservation>("/reservations", { method: "POST", body: { event_id: event.id, seat_ids: [...selected] } });
      navigate(`/checkout/${reservation.id}`);
    } catch (error) {
      if (error instanceof ApiError && error.code === "SEAT_NOT_AVAILABLE") await load();
      toast.show(error instanceof Error ? error.message : "Не удалось забронировать места", "error");
    } finally { setSubmitting(false); }
  };

  if (loading) return <div className="container page-space"><Spinner label="Открываем схему зала" /></div>;
  if (!event) return <div className="container page-space"><EmptyState title="Событие недоступно" text="Возможно, продажи завершены или событие отменено." action={<Link className="button button--primary button--sm" to="/">Вернуться к афише</Link>} /></div>;

  return (
    <div className="event-page">
      <section className="event-hero">
        <div className="container">
          <Link to="/" className="back-link"><ArrowLeft size={17} /> К афише</Link>
          <div className="event-hero__grid">
            <div><span className="eyebrow">{categoryLabel(event.category)} · {event.age_limit}+</span><h1>{event.title}</h1><p>{event.description || "Живое событие, для которого стоит выбрать лучшее место."}</p></div>
            <div className="event-facts"><span><CalendarDays size={19} /><b>{dateTime(event.starts_at, { weekday: "long", year: "numeric" })}</b></span><span><MapPin size={19} /><b>{venue?.name || hall?.name}</b><small>{venue ? `${venue.city}, ${venue.address}` : ""}</small></span><span><Clock3 size={19} /><b>{Math.max(1, Math.round((new Date(event.ends_at).getTime() - new Date(event.starts_at).getTime()) / 3_600_000))} ч.</b><small>Продолжительность</small></span></div>
          </div>
        </div>
      </section>

      <section className="container seat-booking">
        <div className="seat-booking__main">
          <div className="section-heading"><div><span className="eyebrow">{hall?.name}</span><h2>Выберите места</h2></div><span className="availability"><i /> {seats.filter((seat) => seat.status === "AVAILABLE").length} свободно</span></div>
          <div className="smart-pick"><Sparkles size={20} /><div><b>Подобрать лучшие места рядом</b><span>Алгоритм учтёт центр ряда и ваш бюджет</span></div><label>Мест <select value={smartCount} onChange={(event) => setSmartCount(Number(event.target.value))}>{[1,2,3,4,5,6].map((count) => <option key={count}>{count}</option>)}</select></label><label>До <input type="number" value={maxPrice} onChange={(event) => setMaxPrice(event.target.value)} placeholder="₽" /></label><Button variant="secondary" size="sm" onClick={smartSearch}>Подобрать</Button></div>
          <SeatMap seats={seats} selected={selected} onToggle={toggle} />
        </div>
        <aside className="booking-summary">
          <span className="eyebrow">Ваш выбор</span><h2>{selected.size ? `${selected.size} ${selected.size === 1 ? "место" : "места"}` : "Места не выбраны"}</h2>
          {selectedSeats.length ? <div className="selected-list">{selectedSeats.map((seat) => <div key={seat.id}><span><UsersRound size={16} /> {seat.section}, ряд {seat.row}</span><b>№ {seat.number}</b><em>{money(seat.price)}</em></div>)}</div> : <p className="muted">Нажмите на свободные места на схеме или воспользуйтесь подбором.</p>}
          <div className="summary-total"><span>Итого</span><strong>{money(total)}</strong></div>
          <Button size="lg" icon={Ticket} onClick={reserve} disabled={!selected.size || submitting}>{submitting ? "Бронируем…" : user ? "Забронировать" : "Войти и забронировать"}</Button>
          <small className="summary-note">После бронирования места удерживаются за вами 10 минут.</small>
        </aside>
      </section>
    </div>
  );
}
