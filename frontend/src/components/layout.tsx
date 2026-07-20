import {
  Armchair,
  CalendarDays,
  LayoutDashboard,
  LogIn,
  LogOut,
  Menu,
  ShieldCheck,
  Ticket,
  UserRound,
  X,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link, NavLink, Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../auth";
import type { UserRole } from "../types";
import { Button, Spinner } from "./ui";

export function ProtectedRoute({ roles }: { roles?: UserRole[] }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <Spinner label="Проверяем доступ" />;
  if (!user) return <Navigate to={`/login?next=${encodeURIComponent(location.pathname)}`} replace />;
  if (roles && !roles.includes(user.role)) return <Navigate to="/" replace />;
  return <Outlet />;
}

function Logo() {
  return (
    <Link to="/" className="logo" aria-label="SeatLock — на главную">
      <span className="logo__mark"><Armchair size={20} /></span>
      <span>Seat<span>Lock</span></span>
    </Link>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);
  const closeMenu = () => setMenuOpen(false);
  return (
    <div className="app-shell">
      <header className="site-header">
        <div className="container site-header__inner">
          <Logo />
          <nav className={menuOpen ? "main-nav main-nav--open" : "main-nav"} aria-label="Основная навигация">
            <NavLink to="/" onClick={closeMenu} end><CalendarDays size={17} /> Афиша</NavLink>
            {user && <NavLink to="/account" onClick={closeMenu}><Ticket size={17} /> Мои билеты</NavLink>}
            {user && ["ORGANIZER", "ADMIN"].includes(user.role) && (
              <NavLink to="/organizer" onClick={closeMenu}><LayoutDashboard size={17} /> Организатор</NavLink>
            )}
            {user?.role === "ADMIN" && (
              <NavLink to="/admin" onClick={closeMenu}><ShieldCheck size={17} /> Управление</NavLink>
            )}
          </nav>
          <div className="header-actions">
            {user ? (
              <>
                <Link to="/account" className="profile-link">
                  <span>{user.first_name.slice(0, 1)}{user.last_name.slice(0, 1)}</span>
                  <div><strong>{user.first_name}</strong><small>{user.role === "USER" ? "Покупатель" : user.role === "ORGANIZER" ? "Организатор" : "Администратор"}</small></div>
                </Link>
                <Button variant="ghost" size="icon" icon={LogOut} onClick={() => logout()} title="Выйти" aria-label="Выйти" />
              </>
            ) : (
              <Link to="/login" className="button button--secondary button--sm"><LogIn size={17} /> Войти</Link>
            )}
            <button className="menu-toggle" onClick={() => setMenuOpen((open) => !open)} aria-label="Меню">
              {menuOpen ? <X /> : <Menu />}
            </button>
          </div>
        </div>
      </header>
      <main>{children}</main>
      <footer className="site-footer">
        <div className="container site-footer__inner">
          <Logo />
          <p>Безопасное бронирование мест без двойных продаж.</p>
          <div><Link to="/">Афиша</Link><a href="/docs" target="_blank" rel="noreferrer">API</a></div>
        </div>
      </footer>
    </div>
  );
}

export function PageHeader({
  eyebrow,
  title,
  text,
  actions,
}: {
  eyebrow?: string;
  title: string;
  text?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="page-header">
      <div>
        {eyebrow && <span className="eyebrow">{eyebrow}</span>}
        <h1>{title}</h1>
        {text && <p>{text}</p>}
      </div>
      {actions && <div className="page-header__actions">{actions}</div>}
    </div>
  );
}

export function UserIcon() {
  return <UserRound size={18} />;
}
