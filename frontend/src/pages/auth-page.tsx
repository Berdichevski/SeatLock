import { ArrowRight, Armchair, Check, LockKeyhole, Mail, UserRound } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../auth";
import { Button, Field, useToast } from "../components/ui";

export function AuthPage({ mode }: { mode: "login" | "register" }) {
  const { user, login, register } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [loading, setLoading] = useState(false);
  const [form, setForm] = useState({ email: "", password: "", first_name: "", last_name: "", role: "USER" as "USER" | "ORGANIZER" });
  if (user) return <Navigate to={params.get("next") || "/account"} replace />;

  const submit = async (event: FormEvent) => {
    event.preventDefault(); setLoading(true);
    try {
      if (mode === "login") await login(form.email, form.password);
      else await register(form);
      toast.show(mode === "login" ? "Добро пожаловать!" : "Аккаунт создан");
      navigate(params.get("next") || "/account");
    } catch (error) { toast.show(error instanceof Error ? error.message : "Не удалось войти", "error"); }
    finally { setLoading(false); }
  };

  return (
    <div className="auth-page">
      <section className="auth-story"><Link to="/" className="logo logo--light"><span className="logo__mark"><Armchair size={20} /></span><span>Seat<span>Lock</span></span></Link><div><span className="eyebrow">Места для впечатлений</span><h1>{mode === "login" ? "С возвращением" : "Начните с лучшего места"}</h1><p>Один аккаунт для бронирований, электронных билетов и возвратов.</p><ul><li><Check /> Защищённая бронь на время оплаты</li><li><Check /> Билеты всегда под рукой</li><li><Check /> Прозрачный статус каждого заказа</li></ul></div></section>
      <section className="auth-form-wrap">
        <form className="auth-form" onSubmit={submit}>
          <span className="eyebrow">{mode === "login" ? "Личный кабинет" : "Новый аккаунт"}</span><h2>{mode === "login" ? "Войти в SeatLock" : "Создать аккаунт"}</h2><p>{mode === "login" ? "Введите данные, указанные при регистрации." : "Понадобится меньше минуты."}</p>
          {mode === "register" && <div className="form-grid"><Field label="Имя"><div className="input-with-icon"><UserRound /><input required value={form.first_name} onChange={(e) => setForm({ ...form, first_name: e.target.value })} /></div></Field><Field label="Фамилия"><input required value={form.last_name} onChange={(e) => setForm({ ...form, last_name: e.target.value })} /></Field></div>}
          <Field label="Email"><div className="input-with-icon"><Mail /><input type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} placeholder="name@example.com" /></div></Field>
          <Field label="Пароль" hint={mode === "register" ? "Минимум 8 символов" : undefined}><div className="input-with-icon"><LockKeyhole /><input type="password" minLength={mode === "register" ? 8 : 1} required value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></div></Field>
          {mode === "register" && <Field label="Тип аккаунта"><div className="role-choice"><button type="button" className={form.role === "USER" ? "active" : ""} onClick={() => setForm({ ...form, role: "USER" })}><UserRound /> Покупатель<small>Бронировать и покупать билеты</small></button><button type="button" className={form.role === "ORGANIZER" ? "active" : ""} onClick={() => setForm({ ...form, role: "ORGANIZER" })}><Armchair /> Организатор<small>Создавать свои мероприятия</small></button></div></Field>}
          <Button type="submit" size="lg" disabled={loading}>{loading ? "Подождите…" : mode === "login" ? "Войти" : "Зарегистрироваться"}<ArrowRight size={18} /></Button>
          <div className="auth-switch">{mode === "login" ? <>Нет аккаунта? <Link to="/register">Зарегистрироваться</Link></> : <>Уже зарегистрированы? <Link to="/login">Войти</Link></>}</div>
        </form>
      </section>
    </div>
  );
}
