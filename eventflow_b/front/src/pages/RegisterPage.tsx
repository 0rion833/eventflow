// Регистрация: участник и организатор (по пригласительному коду).
import type { ChangeEvent, FormEvent, ReactNode } from "react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../state/AuthContext";
import { AuthArt } from "./LoginPage";
import { IconArrowRight } from "../components/Icons";
import { Nikita } from "../components/Nikita";

const USERNAME_RE = /^[a-zA-Z0-9_.-]{3,32}$/;

function Shell({ children }: { children: ReactNode }) {
  return (
    <div className="auth">
      <div className="auth-form-side">
        <div className="auth-card">
          <Link to="/" className="brand" style={{ marginBottom: 28 }}>
            <span className="brand-mark">
              <Nikita pose="idle" size={30} />
            </span>
            <span className="brand-copy">
              <span className="brand-name">EventFlow</span>
              <span className="brand-tag">night arcade</span>
            </span>
          </Link>
          {children}
        </div>
      </div>
      <AuthArt
        quote="Запись без переполненных залов и пересечений в расписании."
        note="Один профиль — одно расписание, один QR на все активности."
      />
    </div>
  );
}

export function RegisterParticipantPage() {
  const { loginAsParticipant } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ username: "", full_name: "", email: "", password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const set = (key: keyof typeof form) => (e: ChangeEvent<HTMLInputElement>) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  const usernameOk = USERNAME_RE.test(form.username);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    if (!usernameOk) {
      setError("Логин: 3–32 символа, латиница, цифры, точка, дефис или подчёркивание");
      return;
    }
    setBusy(true);
    try {
      await loginAsParticipant({
        username: form.username.trim(),
        full_name: form.full_name.trim(),
        email: form.email.trim(),
        password: form.password,
      });
      navigate("/schedule", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось зарегистрироваться");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Shell>
      <h1 style={{ fontSize: 30, marginBottom: 6 }}>Регистрация участника</h1>
      <p className="muted" style={{ marginBottom: 24 }}>
        Профиль участника: запись на активности, лист ожидания, личное расписание и QR-билет.
      </p>

      {error ? <div className="error-box" style={{ marginBottom: 16 }}>{error}</div> : null}

      <form onSubmit={submit}>
        <div className="form-field">
          <label className="label">Имя и фамилия</label>
          <input
            className="input"
            value={form.full_name}
            onChange={set("full_name")}
            placeholder="Антон Иванов"
            minLength={2}
            maxLength={120}
            required
          />
        </div>
        <div className="form-field">
          <label className="label">Логин</label>
          <input
            className="input"
            value={form.username}
            onChange={set("username")}
            placeholder="anton"
            minLength={3}
            maxLength={32}
            required
            aria-invalid={form.username.length > 0 && !usernameOk}
          />
          <div className="hint">3–32 символа: латиница, цифры, «.», «-», «_»</div>
        </div>
        <div className="form-field">
          <label className="label">Почта</label>
          <input
            className="input"
            type="email"
            autoComplete="email"
            value={form.email}
            onChange={set("email")}
            placeholder="you@example.ru"
            required
          />
        </div>
        <div className="form-field">
          <label className="label">Пароль</label>
          <input
            className="input"
            type="password"
            autoComplete="new-password"
            value={form.password}
            onChange={set("password")}
            placeholder="минимум 8 символов"
            minLength={8}
            maxLength={128}
            required
          />
        </div>

        <button className="btn btn-primary btn-block btn-lg" disabled={busy}>
          {busy ? "Создаём профиль…" : "Создать профиль"} <IconArrowRight size={17} />
        </button>
      </form>

      <div className="auth-switch">
        Уже есть аккаунт? <Link to="/login">Войти</Link>
        <br />
        <span className="tiny faint">
          Проводите мероприятие? <Link to="/register/organizer">Регистрация организатора</Link>
        </span>
      </div>
    </Shell>
  );
}

export function RegisterOrganizerPage() {
  const { loginAsOrganizer } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ org_name: "", email: "", password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const set = (key: keyof typeof form) => (e: ChangeEvent<HTMLInputElement>) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await loginAsOrganizer({
        org_name: form.org_name.trim(),
        email: form.email.trim(),
        password: form.password,
      });
      navigate("/admin", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось зарегистрироваться");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Shell>
      <h1 style={{ fontSize: 30, marginBottom: 6 }}>Регистрация организатора</h1>
      <p className="muted" style={{ marginBottom: 24 }}>
        Аккаунт организатора: залы, план дня, участники и аналитика. Пригласительный код не нужен.
      </p>

      {error ? <div className="error-box" style={{ marginBottom: 16 }}>{error}</div> : null}

      <form onSubmit={submit}>
        <div className="form-field">
          <label className="label">Название организации</label>
          <input
            className="input"
            value={form.org_name}
            onChange={set("org_name")}
            placeholder="Колледж связи №54"
            minLength={3}
            maxLength={120}
            required
          />
        </div>
        <div className="form-field">
          <label className="label">Почта</label>
          <input
            className="input"
            type="email"
            autoComplete="email"
            value={form.email}
            onChange={set("email")}
            placeholder="org@example.ru"
            required
          />
        </div>
        <div className="form-field">
          <label className="label">Пароль</label>
          <input
            className="input"
            type="password"
            autoComplete="new-password"
            value={form.password}
            onChange={set("password")}
            placeholder="минимум 8 символов"
            minLength={8}
            maxLength={128}
            required
          />
        </div>

        <button className="btn btn-primary btn-block btn-lg" disabled={busy}>
          {busy ? "Создаём…" : "Создать аккаунт организатора"} <IconArrowRight size={17} />
        </button>
      </form>

      <div className="auth-switch">
        Уже есть аккаунт? <Link to="/login">Войти</Link>
      </div>
    </Shell>
  );
}
