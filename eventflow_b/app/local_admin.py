"""Локальная админка EventFlow: выдача статуса «Организатор+».

Отдельное FastAPI-приложение, которое слушает ТОЛЬКО 127.0.0.1:12000.
Публичный API (8000) к нему доступа не имеет, поэтому обойти лимит
«гигантского» мероприятия через регистрацию нельзя.

Защита:
- bind на loopback + проверка адреса клиента (только этот компьютер);
- каждое изменение пишется в admin_audit_log.
Ключ не нужен: админка локальная, для проекта колледжа этого достаточно.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import AdminAuditLog, Comment, Event, Registration, User
from app.core.config import settings

app = FastAPI(
    title="EventFlow Local Admin",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

LOOPBACK = {"127.0.0.1", "::1", "localhost"}


def require_loopback(request: Request) -> None:
    client_host = request.client.host if request.client else ""
    if client_host not in LOOPBACK:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Локальная админка доступна только с этого компьютера",
        )


@app.middleware("http")
async def local_admin_headers(request: Request, call_next):
    # CSRF-защита для мутирующих запросов: браузер всегда шлёт Origin на
    # cross-origin POST/PUT/PATCH/DELETE. Чужой сайт не сможет «сходить» в
    # админку и изменить данные (выдать Организатор+) — только с самой
    # страницы админки (тот же origin) запрос пройдёт.
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        origin = (request.headers.get("origin") or "").strip().rstrip("/")
        allowed = {
            f"http://127.0.0.1:{settings.local_admin_port}",
            f"http://localhost:{settings.local_admin_port}",
        }
        if origin not in allowed:
            return JSONResponse(
                status_code=403,
                content={"detail": "Запрос не из админки (Origin не совпадает)"},
            )
    response = await call_next(request)
    response.headers.setdefault("Cache-Control", "no-store")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; img-src 'self' data: https:; style-src 'unsafe-inline'; "
        "script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'",
    )
    return response


def _user_summary(user: User) -> dict:
    return {
        "id": user.id,
        "public_id": user.public_code or f"ID-{user.id}",
        "username": user.username,
        "email": user.email,
        "full_name": user.full_name,
        "org_name": user.org_name,
        "role": user.role,
        "organizer_plus": bool(user.organizer_plus),
        "avatar_url": user.avatar_url,
    }


def _events_count(db: Session, user_id: int) -> int:
    return int(
        db.scalar(select(func.count(Event.id)).where(Event.organizer_id == user_id)) or 0
    )


def _registrations_count(db: Session, user_id: int) -> int:
    return int(
        db.scalar(
            select(func.count(Registration.id)).where(
                Registration.user_id == user_id,
                Registration.status == "active",
            )
        )
        or 0
    )


def _user_detail(db: Session, user: User) -> dict:
    detail = _user_summary(user)
    detail.update(
        {
            "bio": user.bio,
            "website": user.website,
            "telegram": user.telegram,
            "vk": user.vk,
            "github": user.github,
            "created_at": user.created_at.isoformat() if user.created_at else None,
            "events_count": _events_count(db, user.id),
            "registrations_count": _registrations_count(db, user.id),
            "comments_count": int(
                db.scalar(select(func.count(Comment.id)).where(Comment.user_id == user.id)) or 0
            ),
        }
    )
    return detail


def _audit(db: Session, action: str, target: User, detail: str, request: Request) -> None:
    db.add(
        AdminAuditLog(
            action=action,
            actor="local-admin",
            target_user_id=target.id,
            detail=detail,
            ip=request.client.host if request.client else None,
        )
    )


# ── JSON API ────────────────────────────────────────────────────────────

@app.get("/api/health", include_in_schema=False)
def health():
    return {"status": "ok", "app": "eventflow-local-admin"}


@app.get("/api/search", dependencies=[Depends(require_loopback)])
def search_users(q: str = "", db: Session = Depends(get_db)):
    """Поиск по ID, спец-ID, почте, логину или имени (не грузим всю базу)."""
    query = q.strip()
    if not query:
        return {"users": []}

    stmt = select(User)
    if query.isdigit():
        stmt = stmt.where(User.id == int(query))
    else:
        code = query.upper()
        conditions = [
            User.email.ilike(f"%{query}%"),
            User.username.ilike(f"%{query}%"),
            User.full_name.ilike(f"%{query}%"),
            User.org_name.ilike(f"%{query}%"),
        ]
        if code.startswith("EF-"):
            conditions.insert(0, User.public_code == code)
        stmt = stmt.where(or_(*conditions))

    users = db.scalars(stmt.order_by(User.id).limit(20)).all()
    return {"users": [_user_summary(u) for u in users]}


@app.get("/api/users", dependencies=[Depends(require_loopback)])
def list_users(
    q: str = "",
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    """Общий список пользователей (с фильтром q по имени/почте/логину)."""
    limit = max(1, min(limit, 200))
    offset = max(0, offset)
    query = q.strip()

    stmt = select(User)
    if query.isdigit():
        stmt = stmt.where(User.id == int(query))
    elif query:
        code = query.upper()
        conditions = [
            User.email.ilike(f"%{query}%"),
            User.username.ilike(f"%{query}%"),
            User.full_name.ilike(f"%{query}%"),
            User.org_name.ilike(f"%{query}%"),
        ]
        if code.startswith("EF-"):
            conditions.insert(0, User.public_code == code)
        stmt = stmt.where(or_(*conditions))

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    users = db.scalars(stmt.order_by(User.id.desc()).offset(offset).limit(limit)).all()
    return {
        "total": total,
        "offset": offset,
        "limit": limit,
        "users": [_user_summary(u) for u in users],
    }


@app.get("/api/overview", dependencies=[Depends(require_loopback)])
def overview(db: Session = Depends(get_db)):
    """Сводка для дашборда: счётчики и последняя активность."""
    users_total = int(db.scalar(select(func.count()).select_from(User)) or 0)
    organizers = int(
        db.scalar(select(func.count()).select_from(User).where(User.role == "admin")) or 0
    )
    participants = int(
        db.scalar(select(func.count()).select_from(User).where(User.role == "user")) or 0
    )
    guests = int(
        db.scalar(select(func.count()).select_from(User).where(User.role == "guest")) or 0
    )
    events_total = int(db.scalar(select(func.count()).select_from(Event)) or 0)
    events_published = int(
        db.scalar(select(func.count()).select_from(Event).where(Event.is_published)) or 0
    )
    registrations_active = int(
        db.scalar(
            select(func.count()).select_from(Registration).where(Registration.status == "active")
        )
        or 0
    )

    latest_users = db.scalars(
        select(User).order_by(User.id.desc()).limit(6)
    ).all()
    latest_events = db.scalars(
        select(Event).order_by(Event.id.desc()).limit(6)
    ).all()

    return {
        "users": users_total,
        "organizers": organizers,
        "participants": participants,
        "guests": guests,
        "events": events_total,
        "events_published": events_published,
        "registrations": registrations_active,
        "latest_users": [_user_summary(u) for u in latest_users],
        "latest_events": [
            {
                "id": e.id,
                "title": e.title,
                "organizer_id": e.organizer_id,
                "is_published": e.is_published,
                "is_private": e.is_private,
                "starts_at": e.starts_at.isoformat() if e.starts_at else None,
            }
            for e in latest_events
        ],
    }


@app.get("/api/users/{user_id}", dependencies=[Depends(require_loopback)])
def user_detail(user_id: int, db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Пользователь не найден")
    return _user_detail(db, user)


class OrganizerPlusBody(BaseModel):
    enabled: bool


@app.post("/api/users/{user_id}/organizer-plus", dependencies=[Depends(require_loopback)])
def set_organizer_plus(
    user_id: int,
    body: OrganizerPlusBody,
    request: Request,
    db: Session = Depends(get_db),
):
    """Выдать/снять «Организатор+». Только для роли admin."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Пользователь не найден")
    if user.role != "admin":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Статус «Организатор+» доступен только аккаунтам организаторов (admin)",
        )

    user.organizer_plus = bool(body.enabled)
    _audit(
        db,
        "grant_organizer_plus" if body.enabled else "revoke_organizer_plus",
        user,
        f"{'Выдан' if body.enabled else 'Снят'} статус «Организатор+»",
        request,
    )
    db.commit()
    db.refresh(user)
    return _user_detail(db, user)


@app.get("/api/audit", dependencies=[Depends(require_loopback)])
def audit_log(limit: int = 50, db: Session = Depends(get_db)):
    limit = max(1, min(limit, 200))
    rows = db.scalars(
        select(AdminAuditLog).order_by(AdminAuditLog.created_at.desc()).limit(limit)
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "action": row.action,
                "actor": row.actor,
                "target_user_id": row.target_user_id,
                "detail": row.detail,
                "ip": row.ip,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in rows
        ]
    }


_LOG_FILE = Path(__file__).resolve().parent.parent / "data" / "server.log"


@app.get("/api/logs", dependencies=[Depends(require_loopback)])
def server_logs(lines: int = 200):
    """Последние строки лога бэкенда: запросы, ошибки, предупреждения."""
    limit = max(1, min(lines, 1000))
    if not _LOG_FILE.is_file():
        return {"lines": [], "note": "Лог появится после первого запроса к бэкенду"}
    try:
        content = _LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return {"lines": [], "note": "Не удалось прочитать файл лога"}
    return {"lines": content[-limit:]}


@app.exception_handler(Exception)
async def local_admin_error(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=500, content={"detail": "Ошибка локальной админки"})


# ── HTML-панель ─────────────────────────────────────────────────────────

PAGE = """<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>EventFlow · Локальная админка</title>
<style>
  :root { color-scheme: dark; --bg:#08060d; --panel:#120d1e; --line:#2b2440;
          --text:#f4f0ff; --dim:#a79fbe; --violet:#8b5cf6; --ok:#34d399; --danger:#fb7185; }
  * { box-sizing: border-box; }
  body { margin:0; background: radial-gradient(900px 600px at 15% -10%, #2a1350, transparent 60%), var(--bg);
         color:var(--text); font:15px/1.5 "Segoe UI", system-ui, sans-serif; min-height:100vh; }
  main { max-width: 1040px; margin: 0 auto; padding: 34px 20px 80px; }
  h1 { font-size: 26px; margin: 0 0 6px; letter-spacing:-.02em; }
  .sub { color: var(--dim); margin-bottom: 24px; }
  .panel { background: var(--panel); border:1px solid var(--line); border-radius:16px; padding:18px; margin-bottom:18px; }
  .row { display:flex; gap:10px; flex-wrap:wrap; align-items:center; }
  input { background:#0b0813; color:var(--text); border:1px solid var(--line); border-radius:10px;
          padding:11px 13px; font:inherit; min-width:0; }
  input.grow { flex:1; }
  button { background:linear-gradient(135deg,#8b5cf6,#c026d3); color:#fff; border:0; border-radius:10px;
           padding:11px 16px; font:inherit; font-weight:600; cursor:pointer; }
  button.ghost { background:#1a1428; border:1px solid var(--line); }
  button.danger { background:#3a1520; border:1px solid #7f1d3a; color:#ffd7de; }
  .muted { color:var(--dim); }
  .tiny { font-size:12px; }
  .mono { font-family: ui-monospace, Consolas, monospace; }
  table { width:100%; border-collapse:collapse; }
  th, td { text-align:left; padding:9px 8px; border-bottom:1px solid var(--line); font-size:14px; }
  th { color:var(--dim); font-weight:500; }
  .badge { display:inline-block; border:1px solid var(--line); border-radius:999px; padding:2px 9px; font-size:12px; }
  .badge.plus { border-color:#6d28d9; background:#241348; color:#d8ccff; }
  .badge.admin { border-color:#155e75; background:#082f3a; color:#a5f3fc; }
  .profile { display:grid; grid-template-columns: 72px minmax(0,1fr); gap:14px; }
  .avatar { width:72px; height:72px; border-radius:20px; background:#241348; display:grid; place-items:center;
            font-size:26px; font-weight:700; overflow:hidden; }
  .avatar img { width:100%; height:100%; object-fit:cover; }
  .name { font-size:20px; font-weight:700; }
  .grid2 { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:10px; margin-top:14px; }
  .kv { background:#0d0917; border:1px solid var(--line); border-radius:12px; padding:10px 12px; }
  .kv b { display:block; font-size:13px; color:var(--dim); font-weight:500; margin-bottom:2px; }
  .ok { color:var(--ok); } .danger { color:var(--danger); }
  .hidden { display:none !important; }
  a { color:#c4b5fd; }

  /* Логи в стиле «Графана»: тёмная консоль, моноширинный текст,
     цвет по уровню, счётчик ошибок и фильтр. */
  .log-toolbar { display:flex; gap:10px; align-items:center; flex-wrap:wrap; margin-bottom:10px; }
  .log-stats { display:flex; gap:8px; flex-wrap:wrap; font-size:12.5px; }
  .log-stat { border:1px solid var(--line); border-radius:999px; padding:2px 10px; color:var(--dim); }
  .log-stat b { color:var(--text); }
  .log-stat.err b { color:var(--danger); }
  .log-stat.warn b { color:#fbbf24; }
  .log-filter { display:flex; gap:6px; flex-wrap:wrap; }
  .log-filter button { background:#1a1428; border:1px solid var(--line); color:var(--dim); }
  .log-filter button.active { border-color:var(--violet); color:var(--text); background:#241348; }
  .log-view { background:#06040b; border:1px solid var(--line); border-radius:12px; padding:10px 0;
              max-height:480px; overflow:auto; font:12.5px/1.55 ui-monospace, Consolas, monospace;
              white-space:pre-wrap; word-break:break-word; }
  .log-line { display:flex; gap:10px; padding:1px 12px; }
  .log-line:hover { background:#0d0917; }
  .log-time { color:#7c7397; flex:0 0 auto; }
  .log-level { flex:0 0 auto; font-weight:700; width:64px; }
  .log-level.info  { color:#67e8f9; }
  .log-level.error { color:#fb7185; }
  .log-level.warning { color:#fbbf24; }
  .log-level.critical { color:#f87171; text-transform:uppercase; }
  .log-level.debug { color:#a78bfa; }
  .log-msg { color:#d9d4ea; flex:1 1 auto; }
  .log-empty { color:var(--dim); padding:12px; }

  /* Вкладки навигации */
  .tabs { display:flex; gap:6px; flex-wrap:wrap; margin-bottom:16px; border-bottom:1px solid var(--line); padding-bottom:10px; }
  .tab-btn { background:transparent; border:1px solid transparent; color:var(--dim); border-radius:10px;
             padding:9px 15px; font-weight:600; }
  .tab-btn:hover { color:var(--text); background:#1a1428; }
  .tab-btn.active { background:#241348; border-color:#6d28d9; color:#e9ddff; }
  .tab-panel { display:none; }
  .tab-panel.active { display:block; }

  /* Дашборд */
  .stats { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:12px; margin-bottom:20px; }
  .stat-card { background:#0d0917; border:1px solid var(--line); border-radius:14px; padding:14px 16px; }
  .stat-card b { display:block; font-size:26px; letter-spacing:-.02em; }
  .stat-card span { font-size:12.5px; color:var(--dim); }
  .stat-card.violet b { color:#a78bfa; }
  .stat-card.green b { color:var(--ok); }
  .stat-card.rose b { color:var(--danger); }
  .stat-card.cyan b { color:#67e8f9; }
  .dash-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(280px,1fr)); gap:14px; }
  .dash-col h4 { margin:0 0 10px; font-size:14px; color:var(--dim); font-weight:600; text-transform:uppercase; letter-spacing:.04em; }
  .dash-item { display:flex; align-items:center; gap:10px; padding:9px 0; border-bottom:1px solid var(--line); }
  .dash-item:last-child { border-bottom:0; }
  .dash-ava { width:30px; height:30px; flex:0 0 auto; border-radius:9px; background:#241348; display:grid; place-items:center;
              font-size:13px; font-weight:700; overflow:hidden; }
  .dash-ava img { width:100%; height:100%; object-fit:cover; }
  .dash-main { flex:1 1 auto; min-width:0; }
  .dash-main b { display:block; font-size:14px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .dash-main span { font-size:12px; color:var(--dim); }
  .dash-link { font-size:12.5px; color:#a78bfa; text-decoration:none; }

  /* Список пользователей */
  .users-toolbar { display:flex; gap:10px; align-items:center; flex-wrap:wrap; margin-bottom:12px; }
  .users-count { font-size:12.5px; color:var(--dim); }
  .users-nav { display:flex; gap:6px; align-items:center; margin-top:12px; }
  .users-nav button { padding:7px 12px; font-size:13px; }
</style>
</head>
<body>
<main>
  <h1>EventFlow · Локальная админка</h1>
  <div class="sub">Только для этого компьютера. Здесь выдаётся статус «Организатор+» для гигантских мероприятий (10 000 участников).</div>

  <div id="workspace">
    <div class="tabs" id="tabs">
      <button class="tab-btn active" data-tab="overview" onclick="switchTab('overview')">Обзор</button>
      <button class="tab-btn" data-tab="users" onclick="switchTab('users')">Пользователи</button>
      <button class="tab-btn" data-tab="audit" onclick="switchTab('audit')">Журнал</button>
      <button class="tab-btn" data-tab="logs" onclick="switchTab('logs')">Логи</button>
    </div>

    <div class="tab-panel active" id="tab-overview">
      <div class="stats" id="overviewStats"></div>
      <div class="dash-grid">
        <div class="dash-col">
          <h4>Последние пользователи</h4>
          <div id="latestUsers"></div>
        </div>
        <div class="dash-col">
          <h4>Последние мероприятия</h4>
          <div id="latestEvents"></div>
        </div>
      </div>
    </div>

    <div class="tab-panel" id="tab-users">
      <div class="users-toolbar">
        <input id="query" class="grow" placeholder="ID, EF-7K3M9Q, почта, логин или имя"
               oninput="onSearchInput()" onkeydown="if(event.key==='Enter')searchUsers()">
        <button onclick="searchUsers()">Искать</button>
        <button class="ghost" onclick="searchUsers(true)">Сбросить</button>
      </div>
      <div id="usersInfo" class="users-count" style="margin-bottom:8px"></div>
      <div id="usersTable"></div>
      <div class="users-nav" id="usersNav"></div>
    </div>

    <div class="tab-panel" id="tab-audit">
      <div class="row" style="justify-content:space-between;margin-bottom:8px">
        <b>Журнал действий</b>
        <button class="ghost tiny" onclick="loadAudit()">Обновить</button>
      </div>
      <div id="audit"></div>
    </div>

    <div class="tab-panel" id="tab-logs">
      <div class="row" style="justify-content:space-between;margin-bottom:10px">
        <b>Логи сервера</b>
        <button class="ghost tiny" onclick="loadLogs()">Обновить</button>
      </div>
      <div class="log-toolbar">
        <div class="log-stats" id="logStats"></div>
        <div class="log-filter" id="logFilter">
          <button class="active" data-level="all" onclick="setLogFilter(this)">Все</button>
          <button data-level="error" onclick="setLogFilter(this)">Ошибки</button>
          <button data-level="warning" onclick="setLogFilter(this)">Предупреждения</button>
          <button data-level="info" onclick="setLogFilter(this)">INFO</button>
        </div>
      </div>
      <div id="logs" class="log-view"></div>
    </div>

    <div id="profilePanel" class="panel hidden">
      <div id="profile"></div>
    </div>
  </div>
</main>

<script>
let selectedId = null;

function $(id) { return document.getElementById(id); }
function esc(value) { return String(value ?? ""); }
function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = esc(text);
  return node;
}

async function api(path, options = {}) {
  const headers = Object.assign({}, options.headers || {});
  if (options.body) headers["Content-Type"] = "application/json";
  const res = await fetch(path, Object.assign({}, options, { headers }));
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || ("Ошибка " + res.status));
  }
  return data;
}

let usersPage = 0;
const USERS_PER_PAGE = 50;

function switchTab(name) {
  document.querySelectorAll("#tabs .tab-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
  const panel = $("tab-" + name);
  if (panel) panel.classList.add("active");
  if (name !== "users") renderUsersList();
  if (name === "overview" && !$("overviewStats").childElementCount) loadOverview();
  if (name === "users") searchUsers();
  if (name === "audit") loadAudit();
  if (name === "logs" && !$("logs").childElementCount) loadLogs();
}

function initialsFor(name) {
  return String(name || "?").trim().split(/\\s+/).slice(0, 2).map((p) => p[0]?.toUpperCase() || "").join("") || "?";
}

async function searchUsers(reset) {
  if (reset) { usersPage = 0; $("query").value = ""; }
  const q = $("query").value.trim();
  const url = "/api/users?limit=" + USERS_PER_PAGE + "&offset=" + (usersPage * USERS_PER_PAGE) +
              (q ? "&q=" + encodeURIComponent(q) : "");
  $("usersInfo").textContent = "Загружаем…";
  try {
    const data = await api(url);
    $("usersInfo").textContent = data.total
      ? "Пользователей: " + data.total +
        (q ? " · по запросу «" + q + "»" : "") +
        " · показано " + data.users.length
      : "Пользователей пока нет";
    const box = $("usersTable");
    box.replaceChildren();
    if (!data.users.length) {
      box.appendChild(el("div", "muted", "Ничего не найдено"));
      $("usersNav").replaceChildren();
      return;
    }
    const table = el("table");
    const head = el("tr");
    ["ID", "Спец-ID", "Имя / организация", "Почта", "Роль", "Организатор+", ""].forEach((h) => head.appendChild(el("th", "", h)));
    table.appendChild(head);
    for (const u of data.users) {
      const tr = el("tr");
      tr.appendChild(el("td", "mono", u.id));
      tr.appendChild(el("td", "mono", u.public_id));
      const name = el("td");
      name.appendChild(el("div", "", u.full_name || u.username));
      if (u.org_name) name.appendChild(el("div", "tiny muted", u.org_name));
      tr.appendChild(name);
      tr.appendChild(el("td", "tiny muted", u.email));
      tr.appendChild(el("td", "", u.role));
      const plus = el("td");
      plus.appendChild(el("span", "badge" + (u.organizer_plus ? " plus" : ""), u.organizer_plus ? "да" : "нет"));
      tr.appendChild(plus);
      const action = el("td");
      const btn = el("button", "ghost tiny", "Открыть");
      btn.onclick = () => openUser(u.id);
      action.appendChild(btn);
      tr.appendChild(action);
      table.appendChild(tr);
    }
    box.appendChild(table);

    const nav = $("usersNav");
    nav.replaceChildren();
    const pages = Math.ceil(data.total / USERS_PER_PAGE);
    if (usersPage > 0) {
      const prev = el("button", "ghost", "← Назад");
      prev.onclick = () => { usersPage -= 1; searchUsers(); };
      nav.appendChild(prev);
    }
    nav.appendChild(el("span", "users-count", "Страница " + (usersPage + 1) + " из " + (pages || 1)));
    if (usersPage + 1 < pages) {
      const next = el("button", "ghost", "Вперёд →");
      next.onclick = () => { usersPage += 1; searchUsers(); };
      nav.appendChild(next);
    }
  } catch (e) {
    $("usersInfo").textContent = e.message;
  }
}

function onSearchInput() {
  usersPage = 0;
  clearTimeout(onSearchInput._t);
  onSearchInput._t = setTimeout(() => searchUsers(), 300);
}

async function loadOverview() {
  try {
    const d = await api("/api/overview");
    const stats = [
      { label: "Пользователей", value: d.users, cls: "violet" },
      { label: "Организаторов", value: d.organizers, cls: "green" },
      { label: "Участников", value: d.participants, cls: "cyan" },
      { label: "Мероприятий", value: d.events, cls: "rose" },
      { label: "Опубликовано", value: d.events_published, cls: "green" },
      { label: "Активных записей", value: d.registrations, cls: "violet" },
    ];
    const box = $("overviewStats");
    box.replaceChildren();
    for (const s of stats) {
      const card = el("div", "stat-card " + s.cls);
      card.appendChild(el("b", "", s.value));
      card.appendChild(el("span", "", s.label));
      box.appendChild(card);
    }

    const lu = $("latestUsers");
    lu.replaceChildren();
    if (!d.latest_users.length) lu.appendChild(el("div", "muted", "Пока нет пользователей"));
    for (const u of d.latest_users) {
      const item = el("div", "dash-item");
      const ava = el("div", "dash-ava");
      ava.textContent = initialsFor(u.full_name || u.username);
      item.appendChild(ava);
      const main = el("div", "dash-main");
      main.appendChild(el("b", "", u.full_name || u.username));
      main.appendChild(el("span", "", u.email + " · " + (u.role === "admin" ? "организатор" : "участник")));
      item.appendChild(main);
      const open = el("a", "dash-link", "Открыть");
      open.href = "javascript:void(0)";
      open.onclick = () => openUser(u.id);
      item.appendChild(open);
      lu.appendChild(item);
    }

    const le = $("latestEvents");
    le.replaceChildren();
    if (!d.latest_events.length) le.appendChild(el("div", "muted", "Пока нет мероприятий"));
    for (const e of d.latest_events) {
      const item = el("div", "dash-item");
      const ava = el("div", "dash-ava");
      ava.textContent = e.title.slice(0, 1).toUpperCase() || "E";
      item.appendChild(ava);
      const main = el("div", "dash-main");
      main.appendChild(el("b", "", e.title || "Без названия"));
      main.appendChild(el("span", "", "#" + e.id + " · " + (e.is_published ? "опубликовано" : "черновик")));
      item.appendChild(main);
      const open = el("a", "dash-link", "Событие");
      open.href = "javascript:void(0)";
      open.onclick = () => alert("Событие #" + e.id + "\\n" + (e.title || "Без названия"));
      item.appendChild(open);
      le.appendChild(item);
    }
  } catch (e) {
    $("overviewStats").replaceChildren(el("div", "danger", e.message));
  }
}

async function openUser(id) {
  selectedId = id;
  const tab = $("tab-users");
  const back = el("button", "ghost", "← К списку");
  back.onclick = () => { renderUsersList(); searchUsers(); };
  const head = el("div", "row");
  head.appendChild(back);
  head.appendChild(el("span", "muted", "Профиль пользователя"));
  head.style.marginBottom = "14px";
  $("profile").replaceChildren(head, el("div", "muted", "Загружаем профиль…"));
  $("profilePanel").classList.remove("hidden");
  try {
    const u = await api("/api/users/" + id);
    $("profile").replaceChildren(head);
    renderProfile(u);
  } catch (e) {
    $("profile").replaceChildren(head, el("div", "danger", e.message));
  }
}

function renderUsersList() {
  $("profilePanel").classList.add("hidden");
  $("profile").replaceChildren();
}

function kv(label, value) {
  const box = el("div", "kv");
  box.appendChild(el("b", "", label));
  box.appendChild(el("div", "", value === null || value === undefined || value === "" ? "—" : value));
  return box;
}

function renderProfile(u) {
  const wrap = el("div");
  const head = el("div", "profile");
  const avatar = el("div", "avatar");
  if (u.avatar_url) {
    const img = el("img");
    img.src = u.avatar_url;
    img.alt = "";
    img.onerror = () => { avatar.replaceChildren(document.createTextNode((u.full_name || "?").slice(0, 1).toUpperCase())); };
    avatar.appendChild(img);
  } else {
    avatar.textContent = (u.full_name || u.username || "?").slice(0, 1).toUpperCase();
  }
  head.appendChild(avatar);

  const info = el("div");
  const titleRow = el("div", "row");
  titleRow.appendChild(el("span", "name", u.full_name || u.username));
  titleRow.appendChild(el("span", "badge admin", u.role));
  if (u.organizer_plus) titleRow.appendChild(el("span", "badge plus", "Организатор+"));
  info.appendChild(titleRow);
  info.appendChild(el("div", "tiny muted mono", "ID " + u.id + " · " + u.public_id));
  if (u.bio) info.appendChild(el("div", "muted", u.bio));
  head.appendChild(info);
  wrap.appendChild(head);

  const grid = el("div", "grid2");
  grid.appendChild(kv("Почта", u.email));
  grid.appendChild(kv("Организация", u.org_name));
  grid.appendChild(kv("Мероприятий", u.events_count));
  grid.appendChild(kv("Активных записей", u.registrations_count));
  grid.appendChild(kv("Комментариев", u.comments_count));
  grid.appendChild(kv("Создан", u.created_at ? u.created_at.slice(0, 19).replace("T", " ") : "—"));
  grid.appendChild(kv("Сайт", u.website));
  grid.appendChild(kv("Telegram", u.telegram));
  grid.appendChild(kv("VK", u.vk));
  grid.appendChild(kv("GitHub", u.github));
  wrap.appendChild(grid);

  const actions = el("div", "row");
  actions.style.marginTop = "16px";
  const toggle = el("button", u.organizer_plus ? "danger" : "", u.organizer_plus ? "Снять «Организатор+»" : "Выдать «Организатор+»");
  toggle.disabled = u.role !== "admin";
  toggle.title = u.role !== "admin" ? "Сначала аккаунт должен быть организатором (admin)" : "";
  toggle.onclick = async () => {
    toggle.disabled = true;
    try {
      const updated = await api("/api/users/" + u.id + "/organizer-plus", {
        method: "POST",
        body: JSON.stringify({ enabled: !u.organizer_plus }),
      });
      renderProfile(updated);
      await loadAudit();
    } catch (e) {
      alert(e.message);
      toggle.disabled = false;
    }
  };
  actions.appendChild(toggle);
  wrap.appendChild(actions);

  $("profile").replaceChildren(wrap);
}

async function loadAudit() {
  try {
    const data = await api("/api/audit?limit=50");
    const box = $("audit");
    box.replaceChildren();
    if (!data.items.length) {
      box.appendChild(el("div", "muted", "Журнал пока пуст"));
      return;
    }
    const table = el("table");
    const head = el("tr");
    ["Время", "Действие", "Кто", "ID цели", "Детали"].forEach(h => head.appendChild(el("th", "", h)));
    table.appendChild(head);
    for (const item of data.items) {
      const tr = el("tr");
      tr.appendChild(el("td", "tiny mono", item.created_at ? item.created_at.slice(0, 19).replace("T", " ") : ""));
      tr.appendChild(el("td", "tiny", item.action));
      tr.appendChild(el("td", "tiny muted", (item.actor || "") + (item.ip ? " · " + item.ip : "")));
      tr.appendChild(el("td", "mono", item.target_user_id ?? ""));
      tr.appendChild(el("td", "tiny", item.detail || ""));
      table.appendChild(tr);
    }
    box.appendChild(table);
  } catch (e) {
    $("audit").replaceChildren(el("div", "danger", e.message));
  }
}

let logFilter = "all";
let logCache = [];

function logLevel(line) {
  const m = line.match(/\b(INFO|WARNING|ERROR|CRITICAL|DEBUG)\b/);
  if (!m) return "info";
  return m[1].toLowerCase();
}

function renderLogs() {
  const box = $("logs");
  box.replaceChildren();
  const lines = logCache.filter((l) => logFilter === "all" || logLevel(l) === logFilter);
  if (!lines.length) {
    box.appendChild(el("div", "log-empty", logFilter === "all" ? "Лог пока пуст" : "Нет строк этого уровня"));
    $("logStats").replaceChildren();
    return;
  }
  for (const line of lines) {
    const row = el("div", "log-line");
    const m = line.match(/^(\\d{4}-\\d{2}-\\d{2} \\d{2}:\\d{2}:\\d{2})\\s+(\\w+)\\s+(.*)$/);
    if (m) {
      row.appendChild(el("span", "log-time", m[1]));
      const lvl = m[2].toLowerCase();
      row.appendChild(el("span", "log-level " + lvl, m[2] + ":"));
      row.appendChild(el("span", "log-msg", m[3]));
    } else {
      const lvl = logLevel(line);
      row.appendChild(el("span", "log-time", ""));
      row.appendChild(el("span", "log-level " + lvl, ""));
      row.appendChild(el("span", "log-msg", line));
    }
    box.appendChild(row);
  }
  const stats = el("div");
  const count = (l) => logCache.filter((x) => logLevel(x) === l).length;
  stats.appendChild(el("span", "log-stat", el2("Всего", logCache.length)));
  stats.appendChild(el("span", "log-stat err", el2("Ошибки", count("error"))));
  stats.appendChild(el("span", "log-stat warn", el2("Предупреждения", count("warning"))));
  $("logStats").replaceChildren(stats);
}

function el2(label, value) {
  const b = el("b", "", value);
  const span = el("span", "", "");
  span.appendChild(document.createTextNode(label + ": "));
  span.appendChild(b);
  return span;
}

function setLogFilter(btn) {
  logFilter = btn.dataset.level;
  document.querySelectorAll("#logFilter button").forEach((b) => b.classList.toggle("active", b === btn));
  renderLogs();
}

async function loadLogs() {
  $("logs").replaceChildren(el("div", "log-empty", "Загружаем…"));
  try {
    const data = await api("/api/logs?lines=500");
    logCache = data.lines.length ? data.lines : [];
    if (!logCache.length) $("logStats").replaceChildren();
    renderLogs();
  } catch (e) {
    $("logs").replaceChildren(el("div", "danger", e.message));
  }
}

loadOverview();
</script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def index():
    return HTMLResponse(PAGE)
