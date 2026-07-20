import {
  Building2,
  CheckCircle2,
  Edit3,
  FileClock,
  Grid3X3,
  Plus,
  Save,
  ShieldCheck,
  Trash2,
  UserCog,
  Users,
} from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { PageHeader } from "../components/layout";
import { Button, EmptyState, Field, Modal, Spinner, StatusBadge, Tabs, useToast } from "../components/ui";
import { dateTime } from "../lib";
import type { AuditLog, Hall, Seat, User, UserRole, Venue } from "../types";

type AdminTab = "venues" | "users" | "audit";

export function AdminPage() {
  const { user: currentUser } = useAuth();
  const toast = useToast();
  const [tab, setTab] = useState<AdminTab>("venues");
  const [loading, setLoading] = useState(true);
  const [venues, setVenues] = useState<Venue[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [audit, setAudit] = useState<AuditLog[]>([]);
  const [selectedVenue, setSelectedVenue] = useState<Venue | null>(null);
  const [halls, setHalls] = useState<Hall[]>([]);
  const [selectedHall, setSelectedHall] = useState<Hall | null>(null);
  const [seats, setSeats] = useState<Seat[]>([]);
  const [venueModal, setVenueModal] = useState(false);
  const [editingVenue, setEditingVenue] = useState<Venue | null>(null);
  const [venueForm, setVenueForm] = useState({ name: "", address: "", city: "", timezone: "Europe/Moscow", description: "" });
  const [hallModal, setHallModal] = useState(false);
  const [editingHall, setEditingHall] = useState<Hall | null>(null);
  const [hallForm, setHallForm] = useState({ name: "", description: "" });
  const [seatModal, setSeatModal] = useState(false);
  const [seatForm, setSeatForm] = useState({ section: "Партер", rows: "5", seats_per_row: "10", seat_type: "STANDARD" });
  const [userSearch, setUserSearch] = useState("");
  const [auditSearch, setAuditSearch] = useState("");

  const load = async () => {
    setLoading(true);
    try {
      const [venueData, userData, auditData] = await Promise.all([
        api<Venue[]>("/venues?page_size=100", { auth: false }), api<User[]>("/admin/users?page_size=200"), api<AuditLog[]>("/admin/audit-logs?page_size=200"),
      ]);
      setVenues(venueData); setUsers(userData); setAudit(auditData);
      if (selectedVenue) {
        const updatedVenue = venueData.find((item) => item.id === selectedVenue.id) || null; setSelectedVenue(updatedVenue);
        if (updatedVenue) await selectVenue(updatedVenue);
      }
    } catch (error) { toast.show(error instanceof Error ? error.message : "Не удалось загрузить управление", "error"); }
    finally { setLoading(false); }
  };
  useEffect(() => { load(); }, []);

  const selectVenue = async (venue: Venue) => { setSelectedVenue(venue); const items = await api<Hall[]>(`/venues/${venue.id}/halls`, { auth: false }); setHalls(items); setSelectedHall(null); setSeats([]); };
  const selectHall = async (hall: Hall) => { setSelectedHall(hall); setSeats(await api<Seat[]>(`/halls/${hall.id}/seats?page_size=1000`, { auth: false })); };
  const openVenue = (venue?: Venue) => { setEditingVenue(venue || null); setVenueForm(venue ? { name: venue.name, address: venue.address, city: venue.city, timezone: venue.timezone, description: venue.description || "" } : { name: "", address: "", city: "", timezone: "Europe/Moscow", description: "" }); setVenueModal(true); };
  const saveVenue = async (event: FormEvent) => { event.preventDefault(); try { await api(editingVenue ? `/venues/${editingVenue.id}` : "/venues", { method: editingVenue ? "PATCH" : "POST", body: venueForm }); toast.show(editingVenue ? "Площадка обновлена" : "Площадка создана"); setVenueModal(false); await load(); } catch (error) { toast.show(error instanceof Error ? error.message : "Не удалось сохранить", "error"); } };
  const deleteVenue = async (venue: Venue) => { if (!window.confirm(`Удалить площадку «${venue.name}»?`)) return; try { await api(`/venues/${venue.id}`, { method: "DELETE" }); setSelectedVenue(null); setHalls([]); toast.show("Площадка удалена"); await load(); } catch (error) { toast.show(error instanceof Error ? error.message : "Площадка используется", "error"); } };
  const openHall = (hall?: Hall) => { setEditingHall(hall || null); setHallForm(hall ? { name: hall.name, description: hall.description || "" } : { name: "", description: "" }); setHallModal(true); };
  const saveHall = async (event: FormEvent) => { event.preventDefault(); if (!selectedVenue) return; try { await api(editingHall ? `/halls/${editingHall.id}` : `/venues/${selectedVenue.id}/halls`, { method: editingHall ? "PATCH" : "POST", body: hallForm }); toast.show(editingHall ? "Зал обновлён" : "Зал создан"); setHallModal(false); await selectVenue(selectedVenue); } catch (error) { toast.show(error instanceof Error ? error.message : "Не удалось сохранить зал", "error"); } };
  const deleteHall = async (hall: Hall) => { if (!window.confirm(`Удалить зал «${hall.name}»?`)) return; try { await api(`/halls/${hall.id}`, { method: "DELETE" }); toast.show("Зал удалён"); if (selectedVenue) await selectVenue(selectedVenue); } catch (error) { toast.show(error instanceof Error ? error.message : "Зал используется", "error"); } };
  const createSeats = async (event: FormEvent) => { event.preventDefault(); if (!selectedHall) return; const rows = Number(seatForm.rows); const perRow = Number(seatForm.seats_per_row); const payload = { seats: Array.from({ length: rows * perRow }, (_, index) => ({ section: seatForm.section, row: String(Math.floor(index / perRow) + 1), number: String(index % perRow + 1), seat_type: seatForm.seat_type, coordinates: { x: (index % perRow + 1) * 44, y: (Math.floor(index / perRow) + 1) * 44 }, is_active: true })) }; try { await api(`/halls/${selectedHall.id}/seats/bulk`, { method: "POST", body: payload }); toast.show(`Создано ${rows * perRow} мест`); setSeatModal(false); await selectHall(selectedHall); if (selectedVenue) setHalls(await api(`/venues/${selectedVenue.id}/halls`, { auth: false })); } catch (error) { toast.show(error instanceof Error ? error.message : "Не удалось создать места", "error"); } };
  const editSeat = async (seat: Seat) => { const number = window.prompt("Новый номер места", seat.number); if (!number || number === seat.number) return; try { await api(`/seats/${seat.id}`, { method: "PATCH", body: { number } }); toast.show("Место обновлено"); if (selectedHall) await selectHall(selectedHall); } catch (error) { toast.show(error instanceof Error ? error.message : "Номер уже занят", "error"); } };
  const deleteSeat = async (seat: Seat) => { try { await api(`/seats/${seat.id}`, { method: "DELETE" }); toast.show("Место удалено"); if (selectedHall) await selectHall(selectedHall); } catch (error) { toast.show(error instanceof Error ? error.message : "Место используется", "error"); } };
  const updateUser = async (user: User, changes: Partial<{ role: UserRole; is_active: boolean; is_verified: boolean }>) => { try { const updated = await api<User>(`/admin/users/${user.id}`, { method: "PATCH", body: changes }); setUsers((items) => items.map((item) => item.id === updated.id ? updated : item)); toast.show("Доступ пользователя обновлён"); } catch (error) { toast.show(error instanceof Error ? error.message : "Изменение недоступно", "error"); } };

  if (loading) return <div className="container page-space"><Spinner label="Загружаем системные данные" /></div>;
  const filteredUsers = users.filter((user) => `${user.first_name} ${user.last_name} ${user.email}`.toLowerCase().includes(userSearch.toLowerCase()));
  const filteredAudit = audit.filter((item) => `${item.action} ${item.entity_type} ${item.entity_id}`.toLowerCase().includes(auditSearch.toLowerCase()));

  return <div className="dashboard-page admin-page"><div className="container page-space">
    <PageHeader eyebrow="Администрирование" title="Система SeatLock" text="Площадки, схемы залов, доступ пользователей и журнал важных операций." />
    <Tabs active={tab} onChange={(id) => setTab(id as AdminTab)} items={[{ id: "venues", label: "Площадки", count: venues.length }, { id: "users", label: "Пользователи", count: users.length }, { id: "audit", label: "Журнал", count: audit.length }]} />

    {tab === "venues" && <div className="dashboard-content admin-venues"><aside className="resource-sidebar"><div className="section-heading"><div><span className="eyebrow">Инфраструктура</span><h2>Площадки</h2></div><Button size="icon" icon={Plus} onClick={() => openVenue()} title="Добавить площадку" aria-label="Добавить площадку" /></div>{venues.map((venue) => <button key={venue.id} className={selectedVenue?.id === venue.id ? "resource-item resource-item--active" : "resource-item"} onClick={() => selectVenue(venue)}><Building2 /><span><b>{venue.name}</b><small>{venue.city}</small></span><em>{venue.id}</em></button>)}</aside><section className="resource-detail">{selectedVenue ? <><div className="resource-title"><div><span className="eyebrow">{selectedVenue.city}</span><h2>{selectedVenue.name}</h2><p>{selectedVenue.address} · {selectedVenue.timezone}</p></div><div className="row-actions"><Button variant="secondary" size="sm" icon={Edit3} onClick={() => openVenue(selectedVenue)}>Изменить</Button><Button variant="ghost" size="icon" icon={Trash2} onClick={() => deleteVenue(selectedVenue)} title="Удалить" aria-label="Удалить площадку" /></div></div><div className="admin-resource-grid"><div className="hall-list"><div className="section-heading"><div><span className="eyebrow">Пространства</span><h3>Залы</h3></div><Button size="sm" variant="secondary" icon={Plus} onClick={() => openHall()}>Добавить зал</Button></div>{halls.length ? halls.map((hall) => <button key={hall.id} className={selectedHall?.id === hall.id ? "hall-item hall-item--active" : "hall-item"} onClick={() => selectHall(hall)}><span><b>{hall.name}</b><small>{hall.capacity} мест</small></span><div><Edit3 size={15} onClick={(event) => { event.stopPropagation(); openHall(hall); }} /><Trash2 size={15} onClick={(event) => { event.stopPropagation(); deleteHall(hall); }} /></div></button>) : <EmptyState title="Залов пока нет" text="Добавьте первый зал площадки." />}</div><div className="seat-admin">{selectedHall ? <><div className="section-heading"><div><span className="eyebrow">{selectedHall.name}</span><h3>Схема мест</h3></div><Button size="sm" icon={Grid3X3} onClick={() => setSeatModal(true)}>Создать сетку</Button></div>{seats.length ? <div className="seat-admin-grid">{seats.map((seat) => <button key={seat.id} title={`${seat.section}, ряд ${seat.row}, место ${seat.number}`} onDoubleClick={() => editSeat(seat)}><span>{seat.number}</span><small>{seat.row}</small><Trash2 size={11} onClick={(event) => { event.stopPropagation(); deleteSeat(seat); }} /></button>)}</div> : <EmptyState title="Схема пуста" text="Создайте сетку мест по рядам." />}</> : <EmptyState title="Выберите зал" text="Здесь появится его схема мест." />}</div></div></> : <EmptyState icon={Building2} title="Выберите площадку" text="Или создайте новую, чтобы добавить залы и места." action={<Button icon={Plus} onClick={() => openVenue()}>Новая площадка</Button>} />}</section></div>}

    {tab === "users" && <div className="dashboard-content"><div className="section-heading"><div><span className="eyebrow">Контроль доступа</span><h2>Пользователи</h2></div><div className="catalog-search"><Users size={18} /><input value={userSearch} onChange={(event) => setUserSearch(event.target.value)} placeholder="Имя или email" /></div></div><div className="data-table-wrap"><table className="data-table"><thead><tr><th>Пользователь</th><th>Роль</th><th>Активен</th><th>Подтверждён</th><th>Регистрация</th></tr></thead><tbody>{filteredUsers.map((user) => <tr key={user.id}><td><div className="user-cell"><span>{user.first_name[0]}{user.last_name[0]}</span><div><b>{user.first_name} {user.last_name}</b><small>{user.email}</small></div>{user.id === currentUser?.id && <em>Вы</em>}</div></td><td><select value={user.role} disabled={user.id === currentUser?.id} onChange={(event) => updateUser(user, { role: event.target.value as UserRole })}><option value="USER">Покупатель</option><option value="ORGANIZER">Организатор</option><option value="ADMIN">Администратор</option></select></td><td><label className="switch"><input type="checkbox" checked={user.is_active} disabled={user.id === currentUser?.id} onChange={(event) => updateUser(user, { is_active: event.target.checked })} /><span /></label></td><td><label className="switch"><input type="checkbox" checked={user.is_verified} onChange={(event) => updateUser(user, { is_verified: event.target.checked })} /><span /></label></td><td>{dateTime(user.created_at)}</td></tr>)}</tbody></table></div></div>}

    {tab === "audit" && <div className="dashboard-content"><div className="section-heading"><div><span className="eyebrow">Неизменяемая история</span><h2>Журнал действий</h2></div><div className="catalog-search"><FileClock size={18} /><input value={auditSearch} onChange={(event) => setAuditSearch(event.target.value)} placeholder="Действие или объект" /></div></div>{filteredAudit.length ? <div className="audit-timeline">{filteredAudit.map((item) => <article key={item.id}><span className="audit-timeline__icon"><ShieldCheck /></span><div><b>{item.action}</b><p>{item.entity_type} · <span className="mono">{item.entity_id}</span></p>{item.details && <small>{JSON.stringify(item.details)}</small>}</div><time>{dateTime(item.created_at)}</time></article>)}</div> : <EmptyState title="Записей не найдено" text="Измените запрос поиска." />}</div>}
  </div>

  <Modal open={venueModal} onClose={() => setVenueModal(false)} title={editingVenue ? "Изменить площадку" : "Новая площадка"} eyebrow="Инфраструктура"><form className="modal-form" onSubmit={saveVenue}><Field label="Название"><input required value={venueForm.name} onChange={(event) => setVenueForm({ ...venueForm, name: event.target.value })} /></Field><div className="form-grid"><Field label="Город"><input required value={venueForm.city} onChange={(event) => setVenueForm({ ...venueForm, city: event.target.value })} /></Field><Field label="Часовой пояс"><input required value={venueForm.timezone} onChange={(event) => setVenueForm({ ...venueForm, timezone: event.target.value })} /></Field></div><Field label="Адрес"><input required value={venueForm.address} onChange={(event) => setVenueForm({ ...venueForm, address: event.target.value })} /></Field><Field label="Описание"><textarea rows={3} value={venueForm.description} onChange={(event) => setVenueForm({ ...venueForm, description: event.target.value })} /></Field><Button type="submit" icon={Save}>{editingVenue ? "Сохранить" : "Создать площадку"}</Button></form></Modal>
  <Modal open={hallModal} onClose={() => setHallModal(false)} title={editingHall ? "Изменить зал" : "Новый зал"} eyebrow={selectedVenue?.name}><form className="modal-form" onSubmit={saveHall}><Field label="Название зала"><input required value={hallForm.name} onChange={(event) => setHallForm({ ...hallForm, name: event.target.value })} /></Field><Field label="Описание"><textarea rows={3} value={hallForm.description} onChange={(event) => setHallForm({ ...hallForm, description: event.target.value })} /></Field><Button type="submit" icon={Save}>{editingHall ? "Сохранить" : "Создать зал"}</Button></form></Modal>
  <Modal open={seatModal} onClose={() => setSeatModal(false)} title="Создать сетку мест" eyebrow={selectedHall?.name}><form className="modal-form" onSubmit={createSeats}><Field label="Сектор"><input required value={seatForm.section} onChange={(event) => setSeatForm({ ...seatForm, section: event.target.value })} /></Field><div className="form-grid"><Field label="Количество рядов"><input type="number" min="1" max="50" required value={seatForm.rows} onChange={(event) => setSeatForm({ ...seatForm, rows: event.target.value })} /></Field><Field label="Мест в ряду"><input type="number" min="1" max="100" required value={seatForm.seats_per_row} onChange={(event) => setSeatForm({ ...seatForm, seats_per_row: event.target.value })} /></Field></div><Field label="Тип мест"><select value={seatForm.seat_type} onChange={(event) => setSeatForm({ ...seatForm, seat_type: event.target.value })}><option value="STANDARD">Стандарт</option><option value="VIP">VIP</option><option value="ACCESSIBLE">Доступное</option></select></Field><p className="secure-note"><CheckCircle2 size={18} /> Будет создано {Number(seatForm.rows || 0) * Number(seatForm.seats_per_row || 0)} мест с координатами.</p><Button type="submit" icon={Grid3X3}>Создать схему</Button></form></Modal>
  </div>;
}
