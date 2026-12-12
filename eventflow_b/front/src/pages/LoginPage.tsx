// Вход в систему.
import type { FormEvent } from "react";
import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../state/AuthContext";
import { IconArrowRight } from "../components/Icons";
import { Nikita } from "../components/Nikita";

export function AuthArt({ quote, note }: { quote: string; note: string }) {
  return (
    <div className="auth-art">
      <div className="auth-art-inner">
        <div className="row-tight" style={{ marginBottom: 26 }}>
          <span className="brand-mark" style={{ width: 40, height: 40, borderRadius: 13 }}>
            <Nikita pose="wave" size={30} />
          </span>
          <span className="strong" style={{ fontSize: 18 }}>
            EventFlow
          </span>
        </div>
        <div className="auth-art-quote">{quote}</div>
        <div className="muted" style={{ marginTop: 16 }}>
          {note}
        </div>
      </div>
    </div>
  );
}

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const from = (location.state as { from?: string } | null)?.from;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const user = await login(email.trim(), password);
      // Куда идти по умолчанию (без явного редиректа): админ — в панель управления,
      // остальные — в «Мою программу».
      const target = from || (user.role === "admin" ? "/admin" : "/schedule");
      navigate(target, { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось войти");
    } finally {
      setBusy(false);
    }
  };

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

          <h1 style={{ fontSize: 30, marginBottom: 6 }}>С возвращением</h1>
          <p className="muted" style={{ marginBottom: 24 }}>
            Войдите, чтобы записаться на активности и увидеть своё расписание.
          </p>

          {error ? <div className="error-box" style={{ marginBottom: 16 }}>{error}</div> : null}

          <form onSubmit={submit}>
            <div className="form-field">
              <label className="label" htmlFor="email">Почта</label>
              <input
                id="email"
                className="input"
                type="email"
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.ru"
                required
              />
            </div>
            <div className="form-field">
              <label className="label" htmlFor="password">Пароль</label>
              <input
                id="password"
                className="input"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                required
              />
            </div>

            <button className="btn btn-primary btn-block btn-lg" disabled={busy} style={{ marginTop: 6 }}>
              {busy ? "Входим…" : "Войти"} <IconArrowRight size={17} />
            </button>
          </form>

          <div className="auth-switch">
            Нет аккаунта? <Link to="/register/participant">Зарегистрироваться участником</Link>
            <br />
            <span className="tiny faint">
              Организатор? <Link to="/register/organizer">Регистрация с пригласительным кодом</Link>
            </span>
          </div>
        </div>
      </div>
      <AuthArt
        quote="Расписание и запись участников — в одном месте."
        note="Лист ожидания, QR-билеты и аналитика загрузки включены."
      />
    </div>
  );
}
