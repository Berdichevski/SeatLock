import { ArrowLeft } from "lucide-react";
import { Link, Outlet, Route, Routes } from "react-router-dom";
import { AppShell, ProtectedRoute } from "./components/layout";
import { AccountPage } from "./pages/account";
import { AdminPage } from "./pages/admin";
import { AuthPage } from "./pages/auth-page";
import { CheckoutPage } from "./pages/checkout";
import { EventPage } from "./pages/event";
import { HomePage } from "./pages/home";
import { OrganizerPage } from "./pages/organizer";

function ShellRoute() {
  return <AppShell><Outlet /></AppShell>;
}

function NotFoundPage() {
  return <div className="container not-found page-space"><span>404</span><h1>Такого места нет</h1><p>Зато в афише ещё много свободных.</p><Link to="/" className="button button--primary button--md"><ArrowLeft size={18} /> Вернуться к событиям</Link></div>;
}

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<AuthPage mode="login" />} />
      <Route path="/register" element={<AuthPage mode="register" />} />
      <Route element={<ShellRoute />}>
        <Route index element={<HomePage />} />
        <Route path="events/:eventId" element={<EventPage />} />
        <Route element={<ProtectedRoute />}>
          <Route path="checkout/:reservationId" element={<CheckoutPage />} />
          <Route path="account" element={<AccountPage />} />
        </Route>
        <Route element={<ProtectedRoute roles={["ORGANIZER", "ADMIN"]} />}>
          <Route path="organizer" element={<OrganizerPage />} />
        </Route>
        <Route element={<ProtectedRoute roles={["ADMIN"]} />}>
          <Route path="admin" element={<AdminPage />} />
        </Route>
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
