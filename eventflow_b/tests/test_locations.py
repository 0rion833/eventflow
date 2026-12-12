"""Тесты геопозиции участников: согласие, доступ, расстояние, удаление."""

API = "/api/v1"

EVENT_LAT = 55.751244
EVENT_LON = 37.618423


def _event_with_activity(client, organizer):
    event = client.post(
        f"{API}/events",
        headers=organizer,
        json={
            "title": "Гео-тест",
            "starts_at": "2030-05-01T10:00:00Z",
            "ends_at": "2030-05-01T18:00:00Z",
            "is_published": True,
            "latitude": EVENT_LAT,
            "longitude": EVENT_LON,
        },
    )
    assert event.status_code == 201, event.text
    event_id = event.json()["id"]

    activity = client.post(
        f"{API}/events/{event_id}/activities",
        headers=organizer,
        json={
            "title": "Активность",
            "starts_at": "2030-05-01T10:00:00Z",
            "ends_at": "2030-05-01T11:00:00Z",
            "capacity": 50,
        },
    )
    assert activity.status_code == 201, activity.text
    return event_id, activity.json()["id"]


def _register(client, participant, activity_id):
    r = client.post(f"{API}/activities/{activity_id}/registrations", headers=participant)
    assert r.status_code in (200, 201), r.text


def _share(client, participant, event_id, lat=55.760000, lon=37.630000):
    return client.post(
        f"{API}/events/{event_id}/location",
        headers=participant,
        json={"latitude": lat, "longitude": lon, "accuracy": 15.0},
    )


def test_location_requires_auth(client, organizer):
    event_id, _ = _event_with_activity(client, organizer)
    r = client.post(
        f"{API}/events/{event_id}/location",
        json={"latitude": 55.76, "longitude": 37.63},
    )
    assert r.status_code == 401


def test_only_registered_can_share(client, organizer, participant):
    event_id, _ = _event_with_activity(client, organizer)
    r = _share(client, participant, event_id)
    assert r.status_code == 403
    assert "записанные" in r.json()["detail"]


def test_share_returns_distance(client, organizer, participant):
    event_id, activity_id = _event_with_activity(client, organizer)
    _register(client, participant, activity_id)

    r = _share(client, participant, event_id)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["event_id"] == event_id
    assert body["event_latitude"] == EVENT_LAT
    assert body["distance_km"] is not None
    assert 0.5 < body["distance_km"] < 3.0


def test_organizer_sees_latest_locations(client, organizer, participant):
    event_id, activity_id = _event_with_activity(client, organizer)
    _register(client, participant, activity_id)
    assert _share(client, participant, event_id).status_code == 200

    r = client.get(f"{API}/events/{event_id}/locations", headers=organizer)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["event_id"] == event_id
    assert body["retention_days"] >= 0
    assert len(body["items"]) == 1
    item = body["items"][0]
    assert item["full_name"] == "Иван"
    assert item["distance_km"] is not None
    # В выдаче нет e-mail и пароля.
    assert "email" not in item and "password" not in item


def test_participant_cannot_list_all(client, organizer, participant):
    event_id, activity_id = _event_with_activity(client, organizer)
    _register(client, participant, activity_id)
    r = client.get(f"{API}/events/{event_id}/locations", headers=participant)
    assert r.status_code == 403


def test_user_can_delete_own_location(client, organizer, participant):
    event_id, activity_id = _event_with_activity(client, organizer)
    _register(client, participant, activity_id)
    assert _share(client, participant, event_id).status_code == 200

    r = client.delete(f"{API}/events/{event_id}/location", headers=participant)
    assert r.status_code == 204

    body = client.get(f"{API}/events/{event_id}/locations", headers=organizer).json()
    assert body["items"] == []


def test_invalid_coordinates_are_422(client, organizer, participant):
    event_id, activity_id = _event_with_activity(client, organizer)
    _register(client, participant, activity_id)
    r = client.post(
        f"{API}/events/{event_id}/location",
        headers=participant,
        json={"latitude": 120, "longitude": 37.63},
    )
    assert r.status_code == 422


def test_rate_limit_one_point_per_20s(client, organizer, participant):
    event_id, activity_id = _event_with_activity(client, organizer)
    _register(client, participant, activity_id)
    assert _share(client, participant, event_id).status_code == 200
    second = _share(client, participant, event_id, lat=55.761, lon=37.631)
    assert second.status_code == 429


def test_event_needs_both_coordinates(client, organizer):
    r = client.post(
        f"{API}/events",
        headers=organizer,
        json={
            "title": "Только широта",
            "starts_at": "2030-05-01T10:00:00Z",
            "ends_at": "2030-05-01T12:00:00Z",
            "latitude": 55.75,
        },
    )
    assert r.status_code == 422
