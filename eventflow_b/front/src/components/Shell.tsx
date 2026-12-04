// Каркас приложения: слева постоянное меню на десктопе, сверху компактная
// панель на телефоне. Ссылки и действия одинаковые в обоих вариантах.
import type { ReactNode } from "react";
import { useEffect, useState } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { useAuth } from "../state/AuthContext";
import { AmbientBackground } from "./AmbientBackground";
import {
  BACKDROP_LABELS,
  getBackdrop,
  nextBackdrop,
  setBackdrop,
  subscribeBackdrop,
} from "../state/backdrop";
import {
  LogoMark,
  IconMenu,
  IconX,
  IconLogout,
  IconTicket,
  IconChart,
  IconShield,
  IconQr,
  IconUser,
  IconSpark,
} from "./Icons";

function initials(name?: string | null, fallback = "EF") {
  const source = (name || "").trim();
  if (!source) return fallback;
  const parts = source.split(/\s+/).slice(0, 2);
  return parts.map((p) => p[0]?.toUpperCase() ?? "").join("") || fallback;
}

export function Shell({ children }: { children: ReactNode }) {
  const { user, isAdmin, logout } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);
  const [backdrop, setBackdropState] = useState(getBackdrop());
  const location = useLocation();
  const navigate = useNavigate();

  // Менеджеры и проверяющие тоже ведут мероприятия, хотя их глобальная роль — user.
  const [hasManaged, setHasManaged] = useState(false);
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
    api
      .myEvents({ limit: 1 })
      .then((list) => alive && setHasManaged(list.length > 0))
      .catch(() => alive && setHasManaged(false));
    return () => {
      alive = false;
    };
  }, [user?.id, isAdmin]);

  const showOrganizer = isAdmin || hasManaged;

  useEffect(() => {
    setMenuOpen(false);
  }, [location.pathname]);

  useEffect(() => subscribeBackdrop(setBackdropState), []);

  const cycleBackdrop = () => {
    const next = nextBackdrop();
    setBackdrop(next);
    setBackdropState(next);
  };

  const links = (
    <>
      <NavLink to="/program" className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
        Программа
      </NavLink>
      <NavLink to="/calendar" className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
        Календарь
      </NavLink>
      {user && !isAdmin ? (
        <NavLink to="/schedule" className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
          Моя программа
        </NavLink>
      ) : null}
      {showOrganizer ? (
        <NavLink to="/admin" className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
          Организатору
        </NavLink>
      ) : null}
    </>
  );

  const userActions = user ? (
    <>
      <button className="side-menu-item" onClick={() => navigate("/profile")}>
        <IconUser size={16} /> Мой профиль
      </button>
      {user && !isAdmin ? (
        <button className="side-menu-item" onClick={() => navigate("/schedule")}>
          <IconTicket size={16} /> Моя программа
        </button>
      ) : null}
      {showOrganizer ? (
        <>
          <button className="side-menu-item" onClick={() => navigate("/admin")}>
            <IconChart size={16} /> Мои мероприятия
          </button>
          <button className="side-menu-item" onClick={() => navigate("/check-in")}>
            <IconQr size={16} /> QR-вход
          </button>
        </>
      ) : null}
      <button
        className="side-menu-item"
        onClick={() => {
          logout();
          navigate("/");
        }}
      >
        <IconLogout size={16} /> Выйти
      </button>
    </>
  ) : (
    <>
      <Link to="/login" className="side-menu-item">
        <IconUser size={16} /> Войти
      </Link>
      <Link to="/register/participant" className="side-menu-item">
        <IconShield size={16} /> Регистрация
      </Link>
    </>
  );

  return (
    <>
      <AmbientBackground />
      <div className="app">
        <aside className="sidebar">
          <Link to="/" className="brand side-brand" aria-label="EventFlow — на главную">
            <span className="brand-mark">
              <LogoMark />
            </span>
            EventFlow
          </Link>

          <nav className="side-nav">{links}</nav>

          <div className="side-spacer" />

          {user ? (
            <div className="side-user">
              {user.avatar_url ? (
                <img className="avatar nav-avatar-img" src={user.avatar_url} alt="" />
              ) : (
                <span className="avatar">{initials(user.full_name || user.username)}</span>
              )}
              <div style={{ minWidth: 0 }}>
                <div className="small strong side-user-name">
                  {user.full_name || user.username}
                </div>
                <div className="tiny faint mono">{user.public_code || `ID-${user.id}`}</div>
              </div>
            </div>
          ) : null}

          <div className="side-menu">{userActions}</div>

          <button
            className="bg-toggle side-bg"
            onClick={cycleBackdrop}
            title={`Фон: ${BACKDROP_LABELS[backdrop]}. Нажмите, чтобы сменить`}
            aria-label="Сменить фон"
          >
            <IconSpark size={15} />
            <span className="bg-toggle-label">{BACKDROP_LABELS[backdrop]}</span>
          </button>
        </aside>

        <div className="app-body">
          <header className="topbar">
            <Link to="/" className="brand" aria-label="EventFlow — на главную">
              <span className="brand-mark">
                <LogoMark />
              </span>
              EventFlow
            </Link>
            <div className="topbar-actions">
              <button className="bg-toggle" onClick={cycleBackdrop} aria-label="Сменить фон">
                <IconSpark size={15} />
              </button>
              <button
                className="burger"
                aria-label={menuOpen ? "Закрыть меню" : "Открыть меню"}
                onClick={() => setMenuOpen((v) => !v)}
              >
                {menuOpen ? <IconX size={18} /> : <IconMenu size={18} />}
              </button>
            </div>
          </header>

          {menuOpen ? (
            <div className="mobile-menu open">
              <nav className="mobile-links">{links}</nav>
              <div className="side-menu">{userActions}</div>
              <button className="bg-toggle" onClick={cycleBackdrop}>
                <IconSpark size={15} />
                <span className="bg-toggle-label">{BACKDROP_LABELS[backdrop]}</span>
              </button>
            </div>
          ) : null}

          <main className="page">
            <div className="container">{children}</div>
          </main>

          <footer className="footer">
            <div className="container footer-inner">
              <div className="footer-links" style={{ marginLeft: "auto" }}>
                {!user ? (
                  <Link to="/login">Войти</Link>
                ) : !isAdmin ? (
                  <Link to="/schedule">Моя программа</Link>
                ) : null}
              </div>
            </div>
          </footer>
        </div>
      </div>
    </>
  );
}
