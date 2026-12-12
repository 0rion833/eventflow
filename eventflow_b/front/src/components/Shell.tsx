// Минимальный каркас EventFlow.
// ПК: сайдбар с навигацией. Телефон: только нижняя панель; сверху — бренд,
// «Войти» и Никита. Никаких дублирующих меню и футера.
import type { ReactNode } from "react";
import { useEffect, useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { useAuth } from "../state/AuthContext";
import {
  IconCalendar,
  IconChart,
  IconGrid,
  IconLogout,
  IconMenu,
  IconQr,
  IconSpark,
  IconTicket,
  IconUser,
} from "./Icons";
import { EventFlowAssistant } from "./EventFlowAssistant";
import { Nikita } from "./Nikita";
import { openAssistant } from "./magic";

function initials(name?: string | null, fallback = "EF") {
  const source = (name || "").trim();
  if (!source) return fallback;
  return source.split(/\s+/).slice(0, 2).map((part) => part[0]?.toUpperCase() ?? "").join("") || fallback;
}

export function Shell({ children }: { children: ReactNode }) {
  const { user, isAdmin, logout } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();
  const [hasManaged, setHasManaged] = useState(false);

  // Менеджеры и проверяющие могут управлять своими мероприятиями при роли user.
  useEffect(() => {
    let alive = true;
    if (!user) {
      setHasManaged(false);
      return;
    }
    if (isAdmin) {
      setHasManaged(true);
      return;
    }
    api.myEvents({ limit: 1 })
      .then((list) => alive && setHasManaged(list.length > 0))
      .catch(() => alive && setHasManaged(false));
    return () => { alive = false; };
  }, [user?.id, isAdmin]);

  const showOrganizer = isAdmin || hasManaged;

  useEffect(() => setMenuOpen(false), [location.pathname]);

  const mainLinks = (
    <>
      <NavLink to="/" end className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
        <IconSpark size={17} /><span>Главная</span>
      </NavLink>
      <NavLink to="/program" className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
        <IconCalendar size={17} /><span>Программа</span>
      </NavLink>
      <NavLink to="/calendar" className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
        <IconGrid size={17} /><span>Календарь</span>
      </NavLink>
      {user && !isAdmin ? (
        <NavLink to="/schedule" className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
          <IconTicket size={17} /><span>Моё расписание</span>
        </NavLink>
      ) : null}
    </>
  );

  const orgLinks = showOrganizer ? (
    <>
      <NavLink to="/admin" className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
        <IconChart size={17} /><span>Мероприятия</span>
      </NavLink>
      <NavLink to="/check-in" className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
        <IconQr size={17} /><span>Отметка присутствия</span>
      </NavLink>
    </>
  ) : null;

  const links = (
    <>
      <div className="nav-group-label">Навигация</div>
      {mainLinks}
      {orgLinks ? (
        <>
          <div className="nav-group-label nav-group-spaced">Организация</div>
          {orgLinks}
        </>
      ) : null}
    </>
  );

  const accountActions = user ? (
    <>
      <button className="side-menu-item" onClick={() => navigate("/profile")}>
        <IconUser size={16} /> Профиль
      </button>
      <button className="side-menu-item" onClick={() => { logout(); navigate("/"); }}>
        <IconLogout size={16} /> Выйти
      </button>
    </>
  ) : (
    <>
      <Link to="/login" className="side-menu-item"><IconUser size={16} /> Войти</Link>
      <Link to="/register/participant" className="side-menu-item"><IconTicket size={16} /> Регистрация</Link>
    </>
  );

  const brand = (
    <Link to="/" className="brand" aria-label="EventFlow — на главную">
      <span className="brand-mark"><Nikita pose="idle" size={36} eager /></span>
      <span className="brand-copy">
        <span className="brand-name">EventFlow</span>
        <span className="brand-tag">night arcade</span>
      </span>
    </Link>
  );

  return (
    <>
      <EventFlowAssistant />
      <div className="app">
        <aside className="sidebar">
          {brand}
          <nav className="side-nav" aria-label="Основная навигация">{links}</nav>
          <div className="side-spacer" />
          {user ? (
            <div className="side-user">
              {user.avatar_url ? (
                <img className="avatar nav-avatar-img" src={user.avatar_url} alt="" />
              ) : (
                <span className="avatar">{initials(user.full_name || user.username)}</span>
              )}
              <div className="side-user-copy">
                <div className="small strong side-user-name">{user.full_name || user.username}</div>
                <div className="tiny mono">{user.public_code || `ID-${user.id}`}</div>
              </div>
            </div>
          ) : null}
          <div className="side-menu">{accountActions}</div>
        </aside>

        <div className="app-body">
          <header className="topbar">
            {brand}
            <div className="topbar-actions">
              <button type="button" className="topbar-assistant" onClick={openAssistant}>
                <Nikita pose="wave" size={24} />
                <span>Никита</span>
              </button>
            </div>
          </header>

          {/* «Ещё» открывает только то, чего нет в нижней панели. */}
          {menuOpen ? (
            <div className="mobile-menu open">
              {orgLinks ? (
                <nav className="mobile-links" aria-label="Организация">{orgLinks}</nav>
              ) : null}
              <div className="side-menu">{accountActions}</div>
            </div>
          ) : null}

          <main className="page"><div className="container">{children}</div></main>

          <nav className="mobile-dock dock" aria-label="Быстрая навигация">
            <NavLink to="/" end className={({ isActive }) => `dock-item${isActive ? " active" : ""}`}>
              <IconSpark size={20} /><span>Главная</span>
            </NavLink>
            <NavLink to="/program" className={({ isActive }) => `dock-item${isActive ? " active" : ""}`}>
              <IconCalendar size={20} /><span>Программа</span>
            </NavLink>
            <NavLink to="/calendar" className={({ isActive }) => `dock-item${isActive ? " active" : ""}`}>
              <IconGrid size={20} /><span>Календарь</span>
            </NavLink>
            {user ? (
              <NavLink to="/schedule" className={({ isActive }) => `dock-item${isActive ? " active" : ""}`}>
                <IconTicket size={20} /><span>Билеты</span>
              </NavLink>
            ) : (
              <NavLink to="/login" className={({ isActive }) => `dock-item${isActive ? " active" : ""}`}>
                <IconUser size={20} /><span>Войти</span>
              </NavLink>
            )}
            {showOrganizer || user ? (
              <button
                type="button"
                className={`dock-item${menuOpen ? " active" : ""}`}
                onClick={() => setMenuOpen((value) => !value)}
                aria-expanded={menuOpen}
                aria-label="Ещё"
              >
                <IconMenu size={20} /><span>Ещё</span>
              </button>
            ) : null}
          </nav>
        </div>
      </div>
    </>
  );
}
