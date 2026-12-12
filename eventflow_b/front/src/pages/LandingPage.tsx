// Главная: hero, возможности, ближайшие события и вход в программу.
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { EventItem } from "../api/types";
import { EventCard } from "../components/EventCard";
import {
  IconArrowRight,
  IconCalendar,
  IconChart,
  IconGrid,
  IconQr,
  IconSearch,
  IconSpark,
  IconTicket,
  IconUsers,
} from "../components/Icons";
import { EmptyState, LoadingCards } from "../components/ui";
import { Nikita } from "../components/Nikita";
import {
  Marquee,
  Meteors,
  NumberTicker,
  PixelSparkles,
  Reveal,
  openAssistant,
} from "../components/magic";
import { useAuth } from "../state/AuthContext";

const CATEGORIES = [
  "конференции",
  "хакатоны",
  "концерты",
  "олимпиады",
  "театр",
  "спорт",
  "лекции",
  "выставки",
  "митапы",
  "квизы",
];

const QR_ON = new Set([0, 1, 2, 3, 5, 6, 7, 8, 10, 12, 14, 16, 17, 19, 21, 22, 24, 26, 28, 30, 31, 33, 35, 37, 38, 39, 41, 42, 44, 45, 46, 47, 48]);
const QR_CORNER = new Set([0, 1, 2, 7, 9, 14, 42, 46, 47, 48]);

const CAL_ON = new Set([2, 5, 6, 9, 12, 13, 14, 19, 22, 23, 27, 29, 30, 33]);

function MiniCalendar() {
  return (
    <div className="mini-cal" aria-hidden="true">
      {Array.from({ length: 35 }).map((_, index) => (
        <i
          key={index}
          className={index === 17 ? "hot" : CAL_ON.has(index) ? "on" : undefined}
        />
      ))}
    </div>
  );
}

function MiniQr() {
  return (
    <div className="mini-qr" aria-hidden="true">
      {Array.from({ length: 49 }).map((_, index) => (
        <i
          key={index}
          className={QR_CORNER.has(index) ? "corner" : QR_ON.has(index) ? "on" : undefined}
        />
      ))}
    </div>
  );
}

export function LandingPage() {
  const { isAdmin } = useAuth();
  const [events, setEvents] = useState<EventItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [totalEvents, setTotalEvents] = useState(0);
  const [totalActivities, setTotalActivities] = useState(0);
  const [totalParticipants, setTotalParticipants] = useState(0);

  useEffect(() => {
    let alive = true;
    api
      .listEvents({ limit: 100 })
      .then((list) => {
        if (!alive) return;
        setEvents(list.slice(0, 3));
        setTotalEvents(list.length);
        setTotalActivities(
          list.reduce(
            (sum, event) => sum + event.days.reduce((daySum, day) => daySum + day.activity_count, 0),
            0,
          ),
        );
        setTotalParticipants(
          list.reduce(
            (sum, event) => sum + event.days.reduce((daySum, day) => daySum + day.registered_total, 0),
            0,
          ),
        );
      })
      .catch(() => {
        if (alive) setEvents([]);
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, []);

  return (
    <div className="landing">
      <section className="landing-hero">
        <Meteors count={6} />
        <div className="hero-copy">
          <span className="hero-kicker">
            <span className="dot" /> EventFlow · ночная афиша
          </span>
          <h1 className="hero-title">
            Мероприятия, которые <span className="accent">хочется посетить</span>
          </h1>
          <p className="hero-lead">
            Программа, календарь, запись и QR-билеты — в одном потоке. Один профиль,
            и весь вечер под контролем: от афиши до входа в зал.
          </p>
          <div className="hero-actions">
            <Link to="/program" className="btn btn-primary btn-lg">
              Смотреть программу <IconArrowRight size={17} />
            </Link>
            <Link
              to={isAdmin ? "/admin" : "/register/organizer"}
              className="btn btn-ghost btn-lg"
            >
              {isAdmin ? "Создать мероприятие" : "Разместить мероприятие"}
            </Link>
          </div>
          <div className="hero-note">
            <Nikita pose="think" size={26} />
            Никита подскажет, где что лежит — он всегда на связи.
          </div>
        </div>

        <div className="hero-visual">
          <span className="orbit orbit-slow" aria-hidden="true" />
          <span className="orbit orbit-fast" aria-hidden="true" />
          <Meteors count={4} />
          <div className="hero-mascot">
            <div className="pixel-frame">
              <Nikita pose="wave" size={320} eager hi alt="Никита — пиксельный енот-помощник" />
            </div>
          </div>
          <span className="float-chip c1"><IconQr size={13} /> QR-билет</span>
          <span className="float-chip c2"><IconCalendar size={13} /> расписание по дням</span>
          <span className="float-chip c3"><IconSpark size={13} /> Никита онлайн</span>
          <PixelSparkles />
        </div>
      </section>

      <section className="hero-stats" aria-label="Статистика платформы">
        <div className="hero-stat">
          <div className="hero-stat-value"><NumberTicker value={totalEvents} /></div>
          <div className="hero-stat-label">событий в афише</div>
        </div>
        <div className="hero-stat">
          <div className="hero-stat-value"><NumberTicker value={totalActivities} /></div>
          <div className="hero-stat-label">активностей в программе</div>
        </div>
        <div className="hero-stat">
          <div className="hero-stat-value"><NumberTicker value={totalParticipants} /></div>
          <div className="hero-stat-label">записей участников</div>
        </div>
      </section>

      <Marquee items={CATEGORIES} />

      <Reveal>
        <section>
          <div className="landing-section-head">
            <div>
              <span className="eyebrow">Что внутри</span>
              <h2>Всё для события — на одном экране</h2>
              <p>
                От поиска и записи до отметки на входе и аналитики. Без таблиц,
                переписок и потерянных списков.
              </p>
            </div>
            <Link to="/program" className="subtle-link">Открыть программу</Link>
          </div>

          <div className="bento">
            <article className="bento-card bento-wide">
              <span className="bento-icon"><IconCalendar size={20} /></span>
              <h3>Программа и расписание</h3>
              <p>
                События собраны по месяцам, внутри — дни и активности.
                Видно время, место, свободные места и свои записи.
              </p>
              <div className="bento-visual mini-schedule" aria-hidden="true">
                <span><b>09:00</b> Регистрация</span>
                <span><b>10:00</b> Открытие</span>
                <span><b>11:30</b> Воркшоп</span>
                <span><b>13:00</b> Обед</span>
                <span><b>15:00</b> Практика</span>
                <span><b>17:00</b> Защита</span>
              </div>
            </article>

            <article className="bento-card">
              <span className="bento-icon"><IconGrid size={20} /></span>
              <h3>Календарь</h3>
              <p>Месяц, день и поиск по названию или адресу. Событие стоит в день начала.</p>
              <div className="bento-visual"><MiniCalendar /></div>
            </article>

            <article className="bento-card">
              <span className="bento-icon"><IconTicket size={20} /></span>
              <h3>QR-билет</h3>
              <p>Один код на все активности. Скачивается в SVG или PNG прямо из профиля.</p>
              <div className="bento-visual"><MiniQr /></div>
            </article>

            <article className="bento-card">
              <span className="bento-icon"><IconQr size={20} /></span>
              <h3>Отметка входа</h3>
              <p>Сканер камерой показывает крупное «ЕСТЬ» или «НЕТ» — без списков и ручного поиска.</p>
              <div className="bento-visual"><span className="mini-verdict">ЕСТЬ · участник</span></div>
            </article>

            <article className="bento-card">
              <span className="bento-icon"><IconChart size={20} /></span>
              <h3>Аналитика</h3>
              <p>Заполняемость по дням, популярные активности и выгрузки участников в CSV.</p>
              <div className="bento-visual mini-bars" aria-hidden="true">
                <i /><i /><i /><i /><i /><i /><i />
              </div>
            </article>

            <article className="bento-card bento-full">
              <span className="bento-icon"><IconUsers size={20} /></span>
              <div style={{ minWidth: 0, flex: 1 }}>
                <h3>Команда и Никита</h3>
                <p>
                  Роли организатора, менеджера и проверяющего. А если что-то непонятно —
                  Никита подскажет, где искать нужный раздел.
                </p>
              </div>
              <div className="mini-stack" aria-hidden="true">
                <span className="avatar">А</span>
                <span className="avatar">М</span>
                <span className="avatar">К</span>
              </div>
              <button type="button" className="btn btn-ghost btn-sm" onClick={openAssistant}>
                Спросить Никиту <IconArrowRight size={14} />
              </button>
            </article>
          </div>
        </section>
      </Reveal>

      <Reveal>
        <section className="landing-events" aria-label="Ближайшие мероприятия">
          <div className="landing-section-head">
            <div>
              <span className="eyebrow">Афиша</span>
              <h2>Ближайшие события</h2>
              <p>Свежие события из программы. Нажмите на карточку, чтобы увидеть расписание.</p>
            </div>
            <Link to="/program" className="subtle-link">Все мероприятия</Link>
          </div>
          {loading ? (
            <LoadingCards count={3} />
          ) : events.length === 0 ? (
            <EmptyState
              title="Пока нет опубликованных мероприятий"
              text="Новые события появятся здесь после публикации."
              action={isAdmin ? <Link to="/admin" className="btn btn-primary">Открыть управление</Link> : undefined}
            />
          ) : (
            <div className="grid grid-auto">
              {events.map((event) => <EventCard key={event.id} event={event} />)}
            </div>
          )}
        </section>
      </Reveal>

      <Reveal>
        <section>
          <div className="landing-section-head">
            <div>
              <span className="eyebrow">Как это работает</span>
              <h2>Три шага до входа в зал</h2>
            </div>
            <Link to="/register/participant" className="subtle-link">Создать профиль</Link>
          </div>
          <div className="steps">
            <article className="step">
              <h3>Найдите событие</h3>
              <p>Откройте программу или календарь. Фильтры по дате, месяцу и масштабу помогут сузить выбор.</p>
            </article>
            <article className="step">
              <h3>Запишитесь одной кнопкой</h3>
              <p>Запись оформляется на все активности мероприятия сразу. Места и лист ожидания видны на карточке.</p>
            </article>
            <article className="step">
              <h3>Покажите QR на входе</h3>
              <p>Билет лежит в «Моём расписании». Организатор сканирует код и видит «ЕСТЬ» без задержек.</p>
            </article>
          </div>
        </section>
      </Reveal>

      <Reveal>
        <section className="organizer-cta">
          <div className="organizer-cta-copy">
            <span className="eyebrow">Организаторам</span>
            <h2>Соберите событие без таблиц и чатов</h2>
            <p>
              Программа по дням, аудитории, команда с ролями, лимиты и выгрузки —
              в одной панели. Участники видят только актуальные данные.
            </p>
            <ul className="cta-list">
              <li>План дня и активности по времени</li>
              <li>Роли: организатор, менеджер, проверяющий</li>
              <li>Лимиты и лист ожидания</li>
              <li>Выгрузки участников и расписания</li>
            </ul>
            <div className="hero-actions">
              <Link
                to={isAdmin ? "/admin" : "/register/organizer"}
                className="btn btn-primary"
              >
                {isAdmin ? "Перейти в панель" : "Стать организатором"} <IconArrowRight size={16} />
              </Link>
              <button type="button" className="btn btn-ghost" onClick={openAssistant}>
                <IconSearch size={16} /> Как это устроено
              </button>
            </div>
          </div>
          <div className="organizer-cta-art">
            <Nikita pose="happy" size={240} hi />
          </div>
        </section>
      </Reveal>

      <Reveal>
        <section className="faq" aria-label="Частые вопросы">
          <div className="landing-section-head">
            <div>
              <span className="eyebrow">Вопросы</span>
              <h2>Коротко о главном</h2>
            </div>
          </div>
          <details>
            <summary>Нужен ли аккаунт, чтобы смотреть программу?</summary>
            <p>Нет. Программа и календарь открыты всем. Аккаунт нужен для записи, личного расписания и QR-билета.</p>
          </details>
          <details>
            <summary>Как работает запись на мероприятие?</summary>
            <p>На странице события одна кнопка записывает на все активности. Если мест нет, срабатывает лимит мероприятия.</p>
          </details>
          <details>
            <summary>Где найти QR-билет?</summary>
            <p>В разделе «Моё расписание» или в профиле. Код можно сохранить в SVG или PNG и показать на входе.</p>
          </details>
          <details>
            <summary>Можно ли отменить участие?</summary>
            <p>Да, на странице мероприятия есть «Отменить участие». Записи на активности удаляются, места освобождаются.</p>
          </details>
          <details>
            <summary>Кто такой Никита?</summary>
            <p>Пиксельный енот и помощник по интерфейсу. Он подсказывает, где находятся программа, календарь, запись и панель организатора.</p>
          </details>
        </section>
      </Reveal>

      <Reveal>
        <section className="landing-close">
          <Nikita pose="idle" size={86} />
          <h2>Найдите свой следующий вечер</h2>
          <p>Откройте афишу — дальше всё займёт пару кликов. Никита будет рядом.</p>
          <div className="hero-actions">
            <Link to="/program" className="btn btn-primary btn-lg">
              Перейти к программе <IconArrowRight size={17} />
            </Link>
            <Link to="/calendar" className="btn btn-ghost btn-lg">
              <IconCalendar size={17} /> Календарь
            </Link>
          </div>
        </section>
      </Reveal>
    </div>
  );
}




