// «Обзор» — публичная главная страница.
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { EventItem } from "../api/types";
import { useAuth } from "../state/AuthContext";
import { dateRange, peopleLabel } from "../lib/format";
import {
  IconArrowRight,
  IconCalendar,
  IconChart,
  IconDoor,
  IconPin,
  IconQr,
  IconSpark,
  IconTicket,
  IconUsers,
} from "../components/Icons";

const FEATURES = [
  {
    icon: <IconCalendar size={20} />,
    title: "Расписание без накладок",
    text: "Дни и активности в одном полотне. Сервер не даст записать человека на две активности в одно время.",
  },
  {
    icon: <IconDoor size={20} />,
    title: "Место — просто текст",
    text: "Организатор пишет, куда идти: «Главный зал», «Аудитория 3» или «Онлайн».",
  },
  {
    icon: <IconTicket size={20} />,
    title: "Запись одной кнопкой",
    text: "Участник записывается на всё мероприятие сразу — без выбора мест и очередей.",
  },
  {
    icon: <IconQr size={20} />,
    title: "QR-вход за секунду",
    text: "У каждого участника QR-билет и QR-визитка профиля. Организатор открывает QR обычной камерой и отмечает присутствие.",
  },
  {
    icon: <IconChart size={20} />,
    title: "Аналитика мероприятия",
    text: "Записи по дням, популярные активности и выгрузка участников с расписанием в CSV.",
  },
  {
    icon: <IconSpark size={20} />,
    title: "Реакции и эмодзи",
    text: "Каталог анимированных эмодзи — участники поддерживают докладчиков реакциями.",
  },
];

export function LandingPage() {
  const { user, isAdmin } = useAuth();
  const [events, setEvents] = useState<EventItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [emojiCount, setEmojiCount] = useState(1870);

  useEffect(() => {
    let alive = true;
    api
      .listEvents({ limit: 3 })
      .then((list) => alive && setEvents(list))
      .catch(() => alive && setEvents([]))
      .finally(() => alive && setLoading(false));
    // Реальный размер каталога эмодзи, а не захардкоженная цифра.
    api
      .emoji()
      .then((c) => alive && setEmojiCount(c.count))
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, []);

  const totalActivities = events.reduce(
    (sum, e) => sum + e.days.reduce((s, d) => s + d.activity_count, 0),
    0,
  );

  return (
    <div>
      <section className="hero">
        <div className="hero-inner">
          <div className="eyebrow" style={{ marginBottom: 14 }}>
            Конференции · олимпиады · хакатоны
          </div>
          <h1>
            Мероприятия <span className="gradient-text">без накладок</span>
          </h1>
          <p className="hero-lead">
            EventFlow собирает программу и регистрацию в одну систему.
            Участник видит своё расписание и QR-билет, организатор — записи и посещаемость.
          </p>
          <div className="hero-cta">
            <Link to="/program" className="btn btn-primary btn-lg">
              Смотреть программу <IconArrowRight size={17} />
            </Link>
            {isAdmin ? (
              <Link to="/admin" className="btn btn-ghost btn-lg">
                Панель организатора
              </Link>
            ) : user ? (
              <Link to="/schedule" className="btn btn-ghost btn-lg">
                Моя программа
              </Link>
            ) : (
              <Link to="/register/participant" className="btn btn-ghost btn-lg">
                Записаться на мероприятие
              </Link>
            )}
          </div>

          <div className="hero-stats">
            <div>
              <div className="hero-stat-value">{events.length ? new Set(events.map((e) => e.id)).size : 0}</div>
              <div className="hero-stat-label">мероприятий в программе</div>
            </div>
            <div>
              <div className="hero-stat-value">{totalActivities}</div>
              <div className="hero-stat-label">активностей в расписании</div>
            </div>
            <div>
              <div className="hero-stat-value">{emojiCount}</div>
              <div className="hero-stat-label">эмодзи для реакций</div>
            </div>
          </div>
        </div>
      </section>

      <section className="section">
        <div className="section-head">
          <div>
            <div className="eyebrow">Возможности</div>
            <h2 style={{ marginTop: 6 }}>Всё, что нужно организатору</h2>
          </div>
          <Link to="/program" className="btn btn-ghost btn-sm">
            Программа <IconArrowRight size={15} />
          </Link>
        </div>

        <div className="grid grid-3">
          {FEATURES.map((f) => (
            <div key={f.title} className="card">
              <div
                style={{
                  width: 40,
                  height: 40,
                  borderRadius: 12,
                  display: "grid",
                  placeItems: "center",
                  background: "var(--grad-accent-soft)",
                  border: "1px solid var(--border-accent)",
                  color: "#d9ccff",
                  marginBottom: 14,
                }}
              >
                {f.icon}
              </div>
              <h3 style={{ marginBottom: 6 }}>{f.title}</h3>
              <div className="muted small">{f.text}</div>
            </div>
          ))}
        </div>
      </section>

      <section className="section">
        <div className="section-head">
          <div>
            <div className="eyebrow">Ближайшее</div>
            <h2 style={{ marginTop: 6 }}>Скоро в программе</h2>
          </div>
        </div>

        {loading ? (
          <div className="grid grid-auto">
            {[0, 1, 2].map((i) => (
              <div key={i} className="skeleton" style={{ minHeight: 160 }} />
            ))}
          </div>
        ) : events.length === 0 ? (
          <div className="empty">
            <div className="empty-icon">📭</div>
            <div className="empty-title">Пока нет опубликованных мероприятий</div>
            <div className="muted small">
              Организатор публикует событие — и оно сразу появляется здесь.
            </div>
          </div>
        ) : (
          <div className="grid grid-auto">
            {events.map((e) => (
              <Link key={e.id} to={`/event/${e.id}`} className="card card-hover event-card">
                <div className="event-card-cover" />
                <div className="row" style={{ gap: 8 }}>
                  <span className="badge badge-accent">{dateRange(e.starts_at, e.ends_at)}</span>
                  {e.is_private ? <span className="badge">закрытое</span> : null}
                </div>
                <div className="event-card-title">{e.title}</div>
                {e.description ? <div className="muted small clamp-2">{e.description}</div> : null}
                <div className="event-meta">
                  <IconPin size={15} /> {e.address || "Адрес уточняется"}
                </div>
                <div className="event-meta">
                  <IconUsers size={15} /> {peopleLabel(
                    e.days.reduce((s, d) => s + d.registered_total, 0),
                  )} · {e.days_count} дн.
                </div>
                <div className="row" style={{ marginTop: "auto", paddingTop: 8 }}>
                  <span className="map-link">
                    Открыть <IconArrowRight size={14} />
                  </span>
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>

      <section className="section">
        <div className="glass" style={{ padding: "clamp(28px, 4vw, 48px)" }}>
          <div className="row between" style={{ alignItems: "center" }}>
            <div style={{ maxWidth: 560 }}>
              <h2>Готовы провести своё мероприятие?</h2>
              <p className="muted" style={{ marginTop: 10, marginBottom: 0 }}>
                Организатор получает залы с лимитами, план дня, участников со спец-ID,
                лист ожидания, QR-вход и CSV-выгрузки для Excel.
              </p>
            </div>
            <div className="row" style={{ gap: 10 }}>
              {!isAdmin ? (
                <Link to="/register/organizer" className="btn btn-primary btn-lg">
                  Стать организатором
                </Link>
              ) : null}
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
