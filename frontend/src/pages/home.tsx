import { ArrowRight, CalendarDays, MapPin, Search, ShieldCheck, Sparkles, TicketCheck } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { categoryLabel, dateTime, shortDate } from "../lib";
import type { EventItem, Venue } from "../types";
import { EmptyState, Spinner } from "../components/ui";

const visualClass = (category: string) => {
  const value = category.toLowerCase();
  if (value.includes("theatre")) return "event-visual--theatre";
  if (value.includes("sport")) return "event-visual--sport";
  if (value.includes("cinema")) return "event-visual--cinema";
  return "event-visual--concert";
};

export function EventCard({ event, featured = false }: { event: EventItem; featured?: boolean }) {
  return (
    <Link to={`/events/${event.id}`} className={`event-card ${featured ? "event-card--featured" : ""}`}>
      <div className={`event-visual ${visualClass(event.category)}`}>
        <span className="event-visual__date"><strong>{shortDate(event.starts_at).split(" ")[0]}</strong>{shortDate(event.starts_at).split(" ")[1]}</span>
        <span className="event-visual__category">{categoryLabel(event.category)}</span>
        <div className="event-visual__shape" />
      </div>
      <div className="event-card__content">
        <span className="eyebrow">{categoryLabel(event.category)} · {event.age_limit}+</span>
        <h3>{event.title}</h3>
        <p><CalendarDays size={16} /> {dateTime(event.starts_at, { weekday: "short" })}</p>
        <span className="event-card__link">Выбрать места <ArrowRight size={17} /></span>
      </div>
    </Link>
  );
}

export function HomePage() {
  const [events, setEvents] = useState<EventItem[]>([]);
  const [venues, setVenues] = useState<Venue[]>([]);
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("all");
  const [city, setCity] = useState("");

  useEffect(() => {
    Promise.all([
      api<EventItem[]>("/events?page_size=100&sort=starts_at&has_available_seats=true", { auth: false }),
      api<Venue[]>("/venues?page_size=100", { auth: false }),
    ])
      .then(([eventItems, venueItems]) => {
        setEvents(eventItems);
        setVenues(venueItems);
      })
      .finally(() => setLoading(false));
  }, []);

  const categories = [...new Set(events.map((event) => event.category))];
  const cities = [...new Set(venues.map((venue) => venue.city))];
  const filtered = useMemo(
    () =>
      events.filter((event) => {
        const matchesText = event.title.toLowerCase().includes(query.trim().toLowerCase());
        const matchesCategory = category === "all" || event.category === category;
        return matchesText && matchesCategory;
      }),
    [events, query, category],
  );

  const applyCity = async (nextCity: string) => {
    setCity(nextCity);
    const suffix = nextCity ? `&city=${encodeURIComponent(nextCity)}` : "";
    const data = await api<EventItem[]>(`/events?page_size=100&sort=starts_at&has_available_seats=true${suffix}`, { auth: false });
    setEvents(data);
  };

  return (
    <>
      <section className="hero">
        <div className="container hero__grid">
          <div className="hero__copy">
            <span className="eyebrow"><Sparkles size={15} /> Афиша впечатлений</span>
            <h1>Ваше место уже ждёт</h1>
            <p>Концерты, спектакли и события города. Выбирайте место на живой схеме и получайте билет за несколько минут.</p>
            <div className="hero__trust">
              <span><ShieldCheck size={18} /> Место защищено на время оплаты</span>
              <span><TicketCheck size={18} /> Билет сразу в кабинете</span>
            </div>
          </div>
          <div className="hero__panel">
            <div className="hero__number">{events.length || "—"}</div>
            <p>событий с доступными местами</p>
            <div className="hero__line" />
            <small>Актуальная доступность обновляется при каждом открытии схемы зала.</small>
          </div>
        </div>
      </section>

      <section className="catalog-section">
        <div className="container">
          <div className="catalog-heading">
            <div><span className="eyebrow">Ближайшие события</span><h2>Выберите повод выйти из дома</h2></div>
            <div className="catalog-search"><Search size={18} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Название события" aria-label="Поиск по названию" /></div>
          </div>
          <div className="filters-bar">
            <div className="category-filter">
              <button className={category === "all" ? "active" : ""} onClick={() => setCategory("all")}>Все</button>
              {categories.map((item) => <button key={item} className={category === item ? "active" : ""} onClick={() => setCategory(item)}>{categoryLabel(item)}</button>)}
            </div>
            {cities.length > 0 && (
              <label className="city-filter"><MapPin size={17} /><select value={city} onChange={(event) => applyCity(event.target.value)}><option value="">Все города</option>{cities.map((item) => <option key={item}>{item}</option>)}</select></label>
            )}
          </div>

          {loading ? <Spinner label="Собираем афишу" /> : filtered.length ? (
            <div className="events-grid">{filtered.map((event, index) => <EventCard key={event.id} event={event} featured={index === 0 && filtered.length > 2} />)}</div>
          ) : (
            <EmptyState title="События не найдены" text="Попробуйте другой запрос или сбросьте фильтры." action={<button className="button button--secondary button--sm" onClick={() => { setQuery(""); setCategory("all"); applyCity(""); }}>Сбросить фильтры</button>} />
          )}
        </div>
      </section>

      <section className="how-it-works">
        <div className="container">
          <span className="eyebrow">Без лишних шагов</span><h2>От выбора до билета</h2>
          <div className="steps"><article><b>01</b><h3>Найдите событие</h3><p>Фильтры по городу, категории и дате.</p></article><article><b>02</b><h3>Отметьте места</h3><p>Свободные места видны на интерактивной схеме.</p></article><article><b>03</b><h3>Оплатите бронь</h3><p>SeatLock удерживает выбранные места 10 минут.</p></article></div>
        </div>
      </section>
    </>
  );
}
