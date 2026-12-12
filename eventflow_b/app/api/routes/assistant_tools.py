"""Assistant Tools API: доступ ИИ к данным сайта по отдельному токену.

Только для ИИ-клиента («Никита»): поиск и создание мероприятий. ИИ видит
исключительно мероприятия — пользователи, почты, пароли и личные записи
в этих ответах отсутствуют. Авторизация — по сервисному JWT (scope
events:read/events:write), роль в теле — только контекст, права решает токен.

Endpoints:
GET    /assistant/token?role=organizer|participant|guest  (выдача токена, скрыт)
POST   /assistant/events/search       поиск публичных мероприятий
POST   /assistant/events              создать мероприятие (scope events:write)
GET    /assistant/me                  информация о токене ИИ (диагностика)
"""

import hmac

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.async_utils import in_thread
from app.core.config import settings
from app.core.ratelimit import hit
from app.schemas.assistant import (
    ASSISTANT_ROLES,
    AssistantCreateRequest,
    AssistantEventItem,
    AssistantMe,
    AssistantSearchRequest,
    AssistantSearchResponse,
    AssistantTokenResponse,
)
from app.services import assistant_service

router = APIRouter(prefix="/assistant", tags=["assistant"])

# TestClient ходит как «testclient» — это не сетевой адрес и в проде недостижим.
_LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost", "testclient"}


def _assert_issue_allowed(request: Request) -> None:
    """Выдача/отзыв токена: только localhost и (если задан) админ-ключ."""
    host = request.client.host if request.client else ""
    if settings.assistant_token_issue_local_only and host not in _LOCAL_HOSTS:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Выдача токена ИИ разрешена только с localhost. "
            "Для удалённой выдачи задайте ASSISTANT_TOKEN_ISSUE_LOCAL_ONLY=false и ASSISTANT_ADMIN_KEY.",
        )
    admin_key = settings.assistant_admin_key.strip()
    if admin_key:
        provided = request.headers.get("x-assistant-admin-key", "")
        if not hmac.compare_digest(provided, admin_key):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Нужен заголовок X-Assistant-Admin-Key")


class RevokeBody(BaseModel):
    """Отзыв одного токена (jti) или сразу всех (без jti)."""

    jti: str | None = None


def _require_token(
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> assistant_service.ServiceToken:
    """FastAPI-зависимость: проверить Bearer-токен ИИ + лимит по IP."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Требуется токен ИИ в Authorization: Bearer …")
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Пустой токен ИИ")
    return assistant_service.require_service_token(token)


def _rate_limit(request: Request) -> None:
    """Поминутный лимит запросов ИИ (в памяти процесса, как остальные лимиты)."""
    limit = settings.assistant_rate_limit_per_minute
    if limit > 0 and not hit(f"assistant:{request.client.host if request.client else 'unknown'}", limit, 60.0):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Слишком часто. Подождите минуту (лимит {limit} запросов).",
            headers={"Retry-After": "60"},
        )


@router.get(
    "/token",
    response_model=AssistantTokenResponse,
    include_in_schema=False,  # скрыт из /docs: выдаём заранее, а не в проде
)
def assistant_token(request: Request, role: str = "participant"):
    """Выдать токен ИИ (по роли). Только с localhost (и/или по админ-ключу)."""
    _assert_issue_allowed(request)
    host = request.client.host if request.client else "unknown"
    if not hit(f"assistant-token:{host}", 5, 60.0):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Слишком часто запрашиваете токен. Подождите минуту.",
            headers={"Retry-After": "60"},
        )
    if role not in ASSISTANT_ROLES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Недопустимая роль")
    token, expires_at, jti = assistant_service.issue_token(role)
    return AssistantTokenResponse(
        token=token,
        role=role,
        scopes=(["events:read", "events:write"] if role == "organizer" else ["events:read"]),
        expires_at=expires_at,
        jti=jti,
    )


@router.post("/revoke", include_in_schema=False)
def assistant_revoke(request: Request, body: RevokeBody | None = None):
    """Отозвать токен ИИ: конкретный по jti или все выданные до сих пор.

    Постоянный отзыв всех токенов — смена ASSISTANT_TOKEN_VERSION (переживает
    перезапуск); этот endpoint отзывает в памяти процесса.
    """
    _assert_issue_allowed(request)
    revoked = assistant_service.revoke(body.jti if body else None)
    return {
        "revoked": revoked,
        "note": "Смена ASSISTANT_TOKEN_VERSION отзывает все токены навсегда.",
    }


@router.get("/me", response_model=AssistantMe)
def assistant_me(st: assistant_service.ServiceToken = Depends(_require_token)):
    """Кто я (для ИИ и диагностики): роль, scope, жив ли токен."""
    return AssistantMe(
        role=st.role,
        scopes=st.scopes,
        subject=st.subject,
        can_write=st.has_write(),
    )


@router.post("/events/search", response_model=AssistantSearchResponse)
async def assistant_search(
    body: AssistantSearchRequest,
    request: Request,
    db: Session = Depends(get_db),
    st: assistant_service.ServiceToken = Depends(_require_token),
):
    """Поиск публичных мероприятий: «по программированию в казани».

    ИИ может искать по названию и городу. Отвечаем без персональных данных.
    """
    _rate_limit(request)
    return await in_thread(assistant_service.search_events, db, body)


@router.post(
    "/events",
    response_model=AssistantEventItem,
    status_code=status.HTTP_201_CREATED,
)
async def assistant_create_event(
    body: AssistantCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    st: assistant_service.ServiceToken = Depends(_require_token),
):
    """Создать мероприятие от имени ИИ. Только с scope events:write."""
    _rate_limit(request)
    assistant_service.require_write(st)
    return await in_thread(assistant_service.create_event, db, body)