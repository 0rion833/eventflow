"""Тесты ролей события (manager / checker) и команд участников."""

EVENT = {
    "title": "Хакатон",
    "address": "Москва, ул. Ленина, 10",
    "starts_at": "2026-12-01T09:00:00+03:00",
    "ends_at": "2026-12-02T18:00:00+03:00",
    "is_published": True,
}


def _event(client, organizer, **extra):
    r = client.post("/api/v1/events", json={**EVENT, **extra}, headers=organizer)
    assert r.status_code == 201, r.text
    return r.json()


def _activity(client, organizer, event_id, capacity=5, title="Лекция"):
    r = client.post(
        f"/api/v1/events/{event_id}/activities",
        json={
            "title": title,
            "description": "Описание",
            "starts_at": "2026-12-01T10:00:00+03:00",
            "ends_at": "2026-12-01T11:00:00+03:00",
            "capacity": capacity,
        },
        headers=organizer,
    )
    assert r.status_code == 201, r.text
    return r.json()


def _register(client, email="p1@mail.ru", username="p1user", full_name="Пётр"):
    r = client.post(
        "/api/v1/auth/register/participant",
        json={"username": username, "email": email, "full_name": full_name, "password": "secret12"},
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _add_staff(client, organizer, event_id, email, role):
    return client.post(
        f"/api/v1/events/{event_id}/staff",
        json={"email": email, "role": role},
        headers=organizer,
    )


# ── Роли события ────────────────────────────────────────────────────────

def test_manager_manages_program_but_not_settings(client, organizer):
    event = _event(client, organizer)
    manager = _register(client, "manager@mail.ru", "manager", "Мария")

    r = _add_staff(client, organizer, event["id"], "manager@mail.ru", "manager")
    assert r.status_code == 201, r.text
    assert r.json()["role"] == "manager"
    assert r.json()["role_name"] == "Менеджер"

    staff = client.get(f"/api/v1/events/{event['id']}/staff", headers=organizer).json()
    assert [row["email"] for row in staff] == ["manager@mail.ru"]

    mine = client.get("/api/v1/events/mine", headers=manager).json()
    row = next(e for e in mine if e["id"] == event["id"])
    assert row["my_role"] == "manager"

    detail = client.get(f"/api/v1/events/{event['id']}", headers=manager).json()
    assert detail["my_role"] == "manager"

    created = client.post(
        f"/api/v1/events/{event['id']}/activities",
        json={
            "title": "Воркшоп",
            "starts_at": "2026-12-01T12:00:00+03:00",
            "ends_at": "2026-12-01T13:00:00+03:00",
            "capacity": 5,
        },
        headers=manager,
    )
    assert created.status_code == 201, created.text

    assert client.patch(f"/api/v1/events/{event['id']}", json={"title": "Другое"}, headers=manager).status_code == 403
    assert client.delete(f"/api/v1/events/{event['id']}", headers=manager).status_code == 403
    assert _add_staff(client, manager, event["id"], "p1@mail.ru", "checker").status_code == 403


def test_checker_marks_entry_but_cannot_manage(client, organizer, participant):
    event = _event(client, organizer)
    act = _activity(client, organizer, event["id"])
    client.post(f"/api/v1/activities/{act['id']}/registrations", headers=participant)

    checker = _register(client, "checker@mail.ru", "checker", "Олег")
    assert _add_staff(client, organizer, event["id"], "checker@mail.ru", "checker").status_code == 201

    me = client.get("/api/v1/auth/me", headers=participant).json()
    scan = client.post(
        f"/api/v1/events/{event['id']}/check-in",
        params={"token": f"eventflow:{me['public_code']}"},
        headers=checker,
    )
    assert scan.status_code == 200
    assert scan.json()["present"] is True

    short = me["public_code"].split("-", 1)[1]
    scan_short = client.post(
        f"/api/v1/events/{event['id']}/check-in",
        params={"token": short.lower()},
        headers=checker,
    )
    assert scan_short.status_code == 200
    assert scan_short.json()["present"] is True

    scan_link = client.post(
        f"/api/v1/events/{event['id']}/check-in",
        params={"token": f"http://localhost:8080/#/c/{me['public_code']}"},
        headers=checker,
    )
    assert scan_link.status_code == 200
    assert scan_link.json()["present"] is True

    assert client.get(f"/api/v1/activities/{act['id']}/registrations", headers=checker).status_code == 403
    assert client.get(f"/api/v1/events/{event['id']}/analytics", headers=checker).status_code == 403
    assert client.post(
        f"/api/v1/events/{event['id']}/activities",
        json={
            "title": "Чужая активность",
            "starts_at": "2026-12-01T12:00:00+03:00",
            "ends_at": "2026-12-01T13:00:00+03:00",
            "capacity": 5,
        },
        headers=checker,
    ).status_code == 403


def test_staff_cannot_register_on_own_event(client, organizer):
    event = _event(client, organizer)
    act = _activity(client, organizer, event["id"])
    manager = _register(client, "manager@mail.ru", "manager", "Мария")
    assert _add_staff(client, organizer, event["id"], "manager@mail.ru", "manager").status_code == 201

    r = client.post(f"/api/v1/activities/{act['id']}/registrations", headers=manager)
    assert r.status_code == 403
    assert "помощник" in r.json()["detail"].lower()


def test_staff_by_unknown_email(client, organizer):
    event = _event(client, organizer)
    r = _add_staff(client, organizer, event["id"], "nobody@mail.ru", "checker")
    assert r.status_code == 404


def test_staff_duplicate_and_role_change(client, organizer):
    event = _event(client, organizer)
    checker = _register(client, "checker@mail.ru", "checker", "Олег")
    assert _add_staff(client, organizer, event["id"], "checker@mail.ru", "checker").status_code == 201
    assert _add_staff(client, organizer, event["id"], "checker@mail.ru", "manager").status_code == 409

    me = client.get("/api/v1/auth/me", headers=checker).json()
    r = client.patch(
        f"/api/v1/events/{event['id']}/staff/{me['id']}",
        json={"role": "manager"},
        headers=organizer,
    )
    assert r.status_code == 200
    assert r.json()["role"] == "manager"

    assert client.delete(f"/api/v1/events/{event['id']}/staff/{me['id']}", headers=organizer).status_code == 204
    assert client.get(f"/api/v1/events/{event['id']}/staff", headers=organizer).json() == []


# ── Команды участников ──────────────────────────────────────────────────

def test_teams_disabled_by_default(client, organizer, participant):
    event = _event(client, organizer)
    act = _activity(client, organizer, event["id"])
    client.post(f"/api/v1/activities/{act['id']}/registrations", headers=participant)
    assert event["teams_enabled"] is False
    assert client.get(f"/api/v1/events/{event['id']}/teams", headers=participant).status_code == 404


def test_team_flow(client, organizer):
    event = _event(client, organizer)
    act = _activity(client, organizer, event["id"])
    p1 = _register(client, "p1@mail.ru", "p1user", "Пётр")
    p2 = _register(client, "p2@mail.ru", "p2user", "Павел")
    client.post(f"/api/v1/activities/{act['id']}/registrations", headers=p1)
    client.post(f"/api/v1/activities/{act['id']}/registrations", headers=p2)

    r = client.patch(f"/api/v1/events/{event['id']}", json={"teams_enabled": True}, headers=organizer)
    assert r.status_code == 200 and r.json()["teams_enabled"] is True

    created = client.post(f"/api/v1/events/{event['id']}/teams", json={"name": "Альфа"}, headers=p1)
    assert created.status_code == 201, created.text
    team = created.json()
    assert team["my_role"] == "captain"
    assert team["member_count"] == 1
    assert team["is_mine"] is True
    code = team["join_code"]
    assert code and len(code) == 6

    again = client.post(f"/api/v1/events/{event['id']}/teams", json={"name": "Бета"}, headers=p1)
    assert again.status_code == 409

    joined = client.post(f"/api/v1/events/{event['id']}/teams/join", json={"code": code}, headers=p2)
    assert joined.status_code == 200, joined.text
    assert joined.json()["member_count"] == 2

    dup = client.post(f"/api/v1/events/{event['id']}/teams/join", json={"code": code}, headers=p2)
    assert dup.status_code == 409

    p3 = _register(client, "p3@mail.ru", "p3user", "Анна")
    client.post(f"/api/v1/activities/{act['id']}/registrations", headers=p3)
    rows = client.get(f"/api/v1/events/{event['id']}/teams", headers=p3).json()
    assert rows[0]["join_code"] is None
    assert [m["username"] for m in rows[0]["members"]] == ["p1user", "p2user"]

    assert client.delete(f"/api/v1/events/{event['id']}/teams/{team['id']}/membership", headers=p1).status_code == 204
    rows = client.get(f"/api/v1/events/{event['id']}/teams", headers=p2).json()
    assert rows[0]["my_role"] == "captain"
    assert rows[0]["member_count"] == 1

    assert client.delete(f"/api/v1/events/{event['id']}/teams/{team['id']}/membership", headers=p2).status_code == 204
    assert client.get(f"/api/v1/events/{event['id']}/teams", headers=p3).json() == []


def test_team_requires_registration_and_unique_name(client, organizer):
    event = _event(client, organizer)
    act = _activity(client, organizer, event["id"])
    p1 = _register(client, "p1@mail.ru", "p1user", "Пётр")
    p2 = _register(client, "p2@mail.ru", "p2user", "Павел")
    client.patch(f"/api/v1/events/{event['id']}", json={"teams_enabled": True}, headers=organizer)

    blocked = client.post(f"/api/v1/events/{event['id']}/teams", json={"name": "Альфа"}, headers=p1)
    assert blocked.status_code == 403

    client.post(f"/api/v1/activities/{act['id']}/registrations", headers=p1)
    client.post(f"/api/v1/activities/{act['id']}/registrations", headers=p2)
    assert client.post(f"/api/v1/events/{event['id']}/teams", json={"name": "Альфа"}, headers=p1).status_code == 201
    same = client.post(f"/api/v1/events/{event['id']}/teams", json={"name": "Альфа"}, headers=p2)
    assert same.status_code == 409


def test_staff_cannot_create_team(client, organizer, participant):
    event = _event(client, organizer)
    act = _activity(client, organizer, event["id"])
    client.post(f"/api/v1/activities/{act['id']}/registrations", headers=participant)
    client.patch(f"/api/v1/events/{event['id']}", json={"teams_enabled": True}, headers=organizer)
    assert _add_staff(client, organizer, event["id"], "ivan@mail.ru", "manager").status_code == 201

    r = client.post(f"/api/v1/events/{event['id']}/teams", json={"name": "Альфа"}, headers=participant)
    assert r.status_code == 403
