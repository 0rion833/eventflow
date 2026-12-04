"""Тесты новых возможностей: спец-ID, QR-картинки, эмодзи, план дня, карта, CSV."""

import io
import zipfile

EVENT = {
    "title": "Хакатон",
    "address": "Москва, ул. Ленина, 10",
    "starts_at": "2026-12-01T09:00:00+03:00",
    "ends_at": "2026-12-02T18:00:00+03:00",
    "is_published": True,
}


def _event(client, organizer, **extra):
    return client.post("/api/v1/events", json={**EVENT, **extra}, headers=organizer).json()


def _activity(client, organizer, event_id, capacity=5, title="Лекция"):
    return client.post(
        f"/api/v1/events/{event_id}/activities",
        json={"title": title, "description": "Описание", "starts_at": "2026-12-01T10:00:00+03:00",
              "ends_at": "2026-12-01T11:00:00+03:00", "capacity": capacity},
        headers=organizer,
    ).json()


# ── Спец-ID профиля ─────────────────────────────────────────────────────

def test_profile_public_code_and_badge(client, participant):
    me = client.get("/api/v1/auth/me", headers=participant).json()
    assert me["public_code"].startswith("EF-")
    assert len(me["public_code"]) == 9

    badge = client.get("/api/v1/auth/me/qr", headers=participant).json()
    assert badge["payload"].startswith("http")
    assert "/s/" in badge["payload"]
    assert badge["payload"].endswith(me["public_code"].split("-", 1)[1])
    assert client.get("/api/v1/auth/me/qr.png", headers=participant).status_code == 200
    assert client.get("/api/v1/auth/me/qr.svg", headers=participant).status_code == 200


def test_profile_qr_prefers_network_host(client, participant, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "public_base_url", "http://localhost:8080")
    r = client.get(
        "/api/v1/auth/me/qr",
        headers={
            **participant,
            "Host": "127.0.0.1:8000",
            "Referer": "http://192.168.0.7:8080/profile",
        },
    )
    assert r.json()["payload"].startswith("http://192.168.0.7:8080/s/")

    monkeypatch.setattr(settings, "public_base_url", "http://26.199.160.211:8080")
    r = client.get(
        "/api/v1/auth/me/qr",
        headers={**participant, "Host": "127.0.0.1:8000"},
    )
    assert r.json()["payload"].startswith("http://26.199.160.211:8080/s/")


def test_profile_qr_uses_site_port(client, participant, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "public_base_url", "http://localhost:8080")
    r = client.get(
        "/api/v1/auth/me/qr",
        headers={**participant, "Host": "192.168.0.7:8000"},
    )
    # QR ведёт на порт ФРОНТА (settings.frontend_port=8080), а не на порт API-запроса (8000).
    assert r.json()["payload"].startswith("http://192.168.0.7:8080/s/")


def test_short_link_redirects_to_check_page(client):
    r = client.get("/s/YCC9RD", follow_redirects=False)
    assert r.status_code == 307
    assert "/#/c/YCC9RD" in r.headers["location"]


def test_participants_list_has_no_email(client, organizer, participant):
    event = _event(client, organizer)
    act = _activity(client, organizer, event["id"])
    client.post(f"/api/v1/activities/{act['id']}/registrations", headers=participant)

    rows = client.get(f"/api/v1/activities/{act['id']}/registrations", headers=organizer).json()
    assert rows[0]["public_id"].startswith("EF-")
    assert "@" not in rows[0]["public_id"]


# ── QR как картинка ─────────────────────────────────────────────────────

def test_registration_qr_images(client, organizer, participant):
    event = _event(client, organizer)
    act = _activity(client, organizer, event["id"])
    client.post(f"/api/v1/activities/{act['id']}/registrations", headers=participant)

    info = client.get(f"/api/v1/activities/{act['id']}/registrations/me/qr", headers=participant).json()
    assert info["png_url"].endswith(".png") and info["svg_url"].endswith(".svg")

    png = client.get(info["png_url"], headers=participant)
    assert png.status_code == 200 and png.headers["content-type"] == "image/png"
    assert png.content[:4] == b"\x89PNG"

    svg = client.get(info["svg_url"], headers=participant)
    assert svg.status_code == 200
    assert svg.headers["content-type"].startswith("image/svg+xml")

    # чужой пользователь не получит чужой QR
    assert client.get(info["png_url"]).status_code == 401


# ── Эмодзи ──────────────────────────────────────────────────────────────

def test_emoji_catalog_svg_and_pack(client):
    cat = client.get("/api/v1/emoji").json()
    assert cat["vendor"] == "github/gemoji"
    assert cat["count"] > 1000  # весь официальный набор, а не 30
    codes = set(e["code"] for e in cat["emoji"])
    for expected in ("alien", "eyes", "grinning", "heart", "microphone", "fire"):
        assert expected in codes

    # в каталоге у fire сам символ, а не только код
    fire = next(e for e in cat["emoji"] if e["code"] == "fire")
    assert fire["char"] == "🔥"
    assert fire["github_style"] == ":fire:"
    assert fire["static_url"] == "/static/emoji/fire.svg"

    svg = client.get("/api/v1/emoji/fire.svg")
    assert svg.status_code == 200
    assert "animateTransform" in svg.text  # анимация внутри SVG

    pack = client.get("/api/v1/emoji/pack.zip")
    assert pack.status_code == 200
    names = zipfile.ZipFile(io.BytesIO(pack.content)).namelist()
    assert "emoji/catalog.json" in names
    assert "emoji/fire.svg" in names  # fire присутствует в пачке


def test_reactions_toggle(client, organizer, participant):
    event = _event(client, organizer)
    act = _activity(client, organizer, event["id"])

    assert client.post(f"/api/v1/activities/{act['id']}/reactions?emoji=:fire:",
                       headers=participant).status_code == 201
    assert client.post(f"/api/v1/activities/{act['id']}/reactions?emoji=fire",
                       headers=participant).status_code == 201  # повтор не дублирует

    summary = client.get(f"/api/v1/activities/{act['id']}/reactions", headers=participant).json()
    assert summary["reactions"][0]["count"] == 1
    assert summary["reactions"][0]["mine"] is True
    assert summary["reactions"][0]["static_url"] == "/static/emoji/fire.svg"

    assert client.post(f"/api/v1/activities/{act['id']}/reactions?emoji=nope",
                       headers=participant).status_code == 422
    assert client.delete(f"/api/v1/activities/{act['id']}/reactions?emoji=fire",
                         headers=participant).status_code == 204
    assert client.get(f"/api/v1/activities/{act['id']}/reactions").json()["reactions"] == []


def test_guest_cannot_react(client, organizer):
    event = _event(client, organizer)
    act = _activity(client, organizer, event["id"])
    assert client.post(f"/api/v1/activities/{act['id']}/reactions?emoji=fire").status_code in (401, 403)


# ── Адрес и Яндекс.Карты ────────────────────────────────────────────────

def test_event_address_and_maps_link(client, organizer):
    event = _event(client, organizer)
    assert event["address"] == "Москва, ул. Ленина, 10"
    assert event["maps_url"].startswith("https://yandex.ru/maps/?text=")
    assert "%D0%9C%D0%BE%D1%81%D0%BA%D0%B2%D0%B0" in event["maps_url"]  # «Москва»


def test_day_schedule_with_descriptions_and_map(client, organizer, participant):
    event = _event(client, organizer)
    _activity(client, organizer, event["id"])

    sch = client.get(f"/api/v1/events/{event['id']}/schedule?date=2026-12-01").json()
    assert sch["address"] == EVENT["address"]
    assert sch["dates"] == ["2026-12-01"]
    item = sch["items"][0]
    assert item["type"] == "activity"
    assert item["description"] == "Описание"
    assert item["maps_url"].startswith("https://yandex.ru/maps/")

    # гость тоже видит расписание (публичное мероприятие)
    assert client.get(f"/api/v1/events/{event['id']}/schedule").status_code == 200
    assert client.get(f"/api/v1/events/{event['id']}/schedule?date=2026-13-01").status_code == 422


# ── План дня организатора ───────────────────────────────────────────────

def test_day_preset_creates_blocks(client, organizer):
    event = _event(client, organizer)
    preset = client.post(f"/api/v1/events/{event['id']}/blocks/preset?date=2026-12-01", headers=organizer)
    assert preset.status_code == 201
    kinds = [b["kind"] for b in preset.json()]
    assert kinds[0] == "registration" and "lunch" in kinds and kinds[-1] == "closing"
    lunch = next(b for b in preset.json() if b["kind"] == "lunch")
    assert lunch["starts_at"].endswith("13:00:00") or "13:00" in lunch["starts_at"]

    # повторный пресет на тот же день — конфликт
    assert client.post(f"/api/v1/events/{event['id']}/blocks/preset?date=2026-12-01",
                       headers=organizer).status_code == 409


def test_block_to_activity_and_schedule_merge(client, organizer):
    event = _event(client, organizer)
    block = client.post(
        f"/api/v1/events/{event['id']}/blocks",
        json={"title": "Мастер-класс", "kind": "session",
              "starts_at": "2026-12-02T10:00:00", "ends_at": "2026-12-02T12:00:00"},
        headers=organizer,
    ).json()
    room = client.post(f"/api/v1/events/{event['id']}/rooms",
                       json={"name": "А-101", "venue_type": "auditorium"}, headers=organizer).json()

    act = client.post(f"/api/v1/events/{event['id']}/blocks/{block['id']}/activity?room_id={room['id']}",
                      headers=organizer)
    assert act.status_code == 201
    assert act.json()["capacity"] == room["capacity"]  # не больше зала
    assert act.json()["title"] == "Мастер-класс"

    # из обеда активность не создаётся
    preset = client.post(f"/api/v1/events/{event['id']}/blocks/preset?date=2026-12-01", headers=organizer)
    lunch = next(b for b in preset.json() if b["kind"] == "lunch")
    assert client.post(f"/api/v1/events/{event['id']}/blocks/{lunch['id']}/activity",
                       headers=organizer).status_code == 422


def test_blocks_forbidden_for_guest(client, organizer):
    event = _event(client, organizer)
    assert client.post(f"/api/v1/events/{event['id']}/blocks",
                       json={"title": "Блок", "kind": "session",
                             "starts_at": "2026-12-01T10:00:00", "ends_at": "2026-12-01T11:00:00"}
                       ).status_code in (401, 403)


def test_block_visibility_respects_private_event(client, organizer):
    private = _event(client, organizer, is_private=True)
    assert client.post(f"/api/v1/events/{private['id']}/blocks/preset?date=2026-12-01",
                       headers=organizer).status_code == 201
    # гость не видит блоки закрытого мероприятия
    assert client.get(f"/api/v1/events/{private['id']}/blocks").status_code == 404


# ── CSV для организаторов ───────────────────────────────────────────────

def test_participants_csv_contains_public_id(client, organizer, participant):
    event = _event(client, organizer)
    act = _activity(client, organizer, event["id"])
    client.post(f"/api/v1/activities/{act['id']}/registrations", headers=participant)
    code = client.get("/api/v1/auth/me", headers=participant).json()["public_code"]

    csv = client.get(f"/api/v1/events/{event['id']}/participants.csv", headers=organizer)
    assert csv.status_code == 200
    assert csv.text.startswith("\ufeff")            # BOM для Excel
    assert "Спец-ID" in csv.text.splitlines()[0]
    assert code in csv.text


def test_schedule_csv_with_blocks_and_load(client, organizer, participant):
    event = _event(client, organizer)
    client.post(f"/api/v1/events/{event['id']}/blocks/preset?date=2026-12-01", headers=organizer)
    act = _activity(client, organizer, event["id"])
    client.post(f"/api/v1/activities/{act['id']}/registrations", headers=participant)

    csv = client.get(f"/api/v1/events/{event['id']}/schedule.csv", headers=organizer)
    assert csv.status_code == 200
    lines = csv.text.splitlines()
    assert "Вместимость" in lines[0] and "Лист ожидания" in lines[0]
    assert any("Обед" in line for line in lines)
    assert any("Активность" in line for line in lines)
    assert client.get(f"/api/v1/events/{event['id']}/schedule.csv").status_code in (401, 403)

# ── Эмодзи: анимация прямо в пикере и локальный репозиторий ─────────────

def test_emoji_catalog_has_animated_preview(client):
    """Каталог отдаёт сам символ (🔥) и ссылку на анимированный SVG."""
    cat = client.get("/api/v1/emoji").json()
    assert cat["static_base"] == "/static/emoji"
    fire = next(e for e in cat["emoji"] if e["code"] == "fire")
    assert fire["char"] == "🔥"
    assert fire["svg_url"] == "/api/v1/emoji/fire.svg"
    assert fire["static_url"] == "/static/emoji/fire.svg"
    # картинка реально отдаётся с анимацией
    svg = client.get(fire["svg_url"])
    assert svg.status_code == 200
    assert "animateTransform" in svg.text
    static_svg = client.get(fire["static_url"])
    assert static_svg.status_code == 200
    assert "animateTransform" in static_svg.text


def test_emoji_catalog_has_fluent_animation(client):
    """У эмодзи есть ссылка на анимированный WebP Fluent, и она отдаётся."""
    import pytest

    cat = client.get("/api/v1/emoji").json()
    fire = next(e for e in cat["emoji"] if e["code"] == "fire")

    url = fire.get("animated_url")
    if not url:
        pytest.skip("библиотека Fluent не собрана (scripts/build_fluent_emoji.py)")

    response = client.get(url)
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/webp"
    assert response.content[:4] == b"RIFF"  # сигнатура WebP


def test_emoji_static_repo_is_served(client):
    """Локальная копия репозитория эмодзи раздаётся из /static/."""
    svg = client.get("/static/emoji/inline/fire.svg")
    assert svg.status_code == 200
    assert svg.headers["content-type"].startswith("image/svg+xml")
    assert "animateTransform" in svg.text

    # сам репозиторий на месте
    data = client.get("/static/vendor/gemoji/db/emoji.json")
    assert data.status_code == 200
    assert data.json()[0]["emoji"] == "😀"  # первая запись gemoji


# ── QR в <img>: namespace обязателен ────────────────────────────────────

def test_qr_svg_is_valid_standalone_document(client, organizer, participant):
    """Без xmlns браузер рисует пустой (белый) экран вместо QR."""
    event = _event(client, organizer)
    act = _activity(client, organizer, event["id"])
    client.post(f"/api/v1/activities/{act['id']}/registrations", headers=participant)

    svg = client.get(f"/api/v1/activities/{act['id']}/registrations/me/qr.svg", headers=participant)
    assert svg.status_code == 200
    assert svg.headers["content-type"].startswith("image/svg+xml")
    assert 'xmlns="http://www.w3.org/2000/svg"' in svg.text
    assert svg.text.lstrip().startswith("<svg")

    badge = client.get("/api/v1/auth/me/qr.svg", headers=participant)
    assert 'xmlns="http://www.w3.org/2000/svg"' in badge.text


# ── CSV участников: короткий список людей ───────────────────────────────

def test_participants_csv_is_short_people_list(client, organizer, participant):
    event = _event(client, organizer)
    first = _activity(client, organizer, event["id"], title="Первая")
    # вторая активность без зала — конфликта по залу нет
    second = client.post(
        f"/api/v1/events/{event['id']}/activities",
        json={
            "title": "Вторая",
            "starts_at": "2026-12-01T12:00:00+03:00",
            "ends_at": "2026-12-01T13:00:00+03:00",
            "capacity": 5,
        },
        headers=organizer,
    ).json()

    for activity in (first, second):
        assert (
            client.post(f"/api/v1/activities/{activity['id']}/registrations", headers=participant).status_code
            == 201
        )

    csv = client.get(f"/api/v1/events/{event['id']}/participants.csv", headers=organizer)
    assert csv.status_code == 200
    lines = csv.text.lstrip("\ufeff").strip().splitlines()

    assert lines[0] == "Спец-ID,Имя,Почта"
    assert len(lines) == 2, "один человек — одна строка, без дублей по активностям"
    assert "@mail.ru" in lines[1]
    for legacy in ("Логин", "Присутствовал", "Активность", "Статус"):
        assert legacy not in csv.text


# ── Регистрация организатора без пригласительного кода ───────────────────

def test_organizer_can_register_without_invite(client):
    r = client.post(
        "/api/v1/auth/register/organizer",
        json={"org_name": "Новый Вуз", "email": "neworg@mail.ru", "password": "secret12"},
    )
    assert r.status_code == 201, r.text
    assert r.json()["role"] == "admin"


def test_wrong_invite_code_still_rejected(client):
    r = client.post(
        "/api/v1/auth/register/organizer",
        json={
            "org_name": "Плохой Вуз",
            "email": "badorg@mail.ru",
            "password": "secret12",
            "invite_code": "wrong-code-123",
        },
    )
    assert r.status_code == 403
