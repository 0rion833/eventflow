"""Тесты «моей геопозиции» и рекомендаций рядом."""

API = "/api/v1"
HOME = {"latitude": 55.751244, "longitude": 37.618423, "accuracy": 20.0}


def _event(client, organizer, title, lat, lon, published=True, private=False):
    r = client.post(
        f"{API}/events",
        headers=organizer,
        json={
            "title": title,
            "starts_at": "2030-05-01T10:00:00Z",
            "ends_at": "2030-05-01T18:00:00Z",
            "is_published": published,
            "is_private": private,
            "latitude": lat,
            "longitude": lon,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_my_location_requires_auth(client):
    assert client.put(f"{API}/users/me/location", json=HOME).status_code == 401
    assert client.get(f"{API}/users/me/location").status_code == 401


def test_save_get_delete_my_location(client, participant):
    saved = client.put(f"{API}/users/me/location", headers=participant, json=HOME)
    assert saved.status_code == 200, saved.text
    assert saved.json()["latitude"] == HOME["latitude"]

    got = client.get(f"{API}/users/me/location", headers=participant)
    assert got.status_code == 200
    assert got.json()["longitude"] == HOME["longitude"]

    assert client.delete(f"{API}/users/me/location", headers=participant).status_code == 204
    assert client.get(f"{API}/users/me/location", headers=participant).status_code == 404


def test_nearby_without_location_is_409(client, participant):
    r = client.get(f"{API}/events/nearby", headers=participant)
    assert r.status_code == 409


def test_nearby_sorted_and_only_public(client, organizer, participant):
    near = _event(client, organizer, "Рядом", 55.760000, 37.630000)
    far = _event(client, organizer, "Далеко", 55.900000, 37.900000)
    _event(client, organizer, "Черновик", 55.752000, 37.619000, published=False)
    _event(client, organizer, "Закрытое", 55.753000, 37.620000, private=True)

    assert client.put(f"{API}/users/me/location", headers=participant, json=HOME).status_code == 200
    r = client.get(f"{API}/events/nearby?limit=10", headers=participant)
    assert r.status_code == 200, r.text
    body = r.json()
    ids = [item["id"] for item in body["items"]]
    assert near in ids and far in ids
    # черновик и закрытое не рекомендуются
    assert len(ids) == 2
    assert ids[0] == near
    distances = [item["distance_km"] for item in body["items"]]
    assert distances == sorted(distances)
    assert body["items"][0]["url"] == f"/#/event/{near}"


def test_invalid_my_location_is_422(client, participant):
    r = client.put(
        f"{API}/users/me/location",
        headers=participant,
        json={"latitude": 200, "longitude": 37.6},
    )
    assert r.status_code == 422


def test_nearby_limit_is_capped(client, organizer, participant):
    for i in range(5):
        _event(client, organizer, f"Событие {i}", 55.76 + i * 0.001, 37.63)
    client.put(f"{API}/users/me/location", headers=participant, json=HOME)
    r = client.get(f"{API}/events/nearby?limit=2", headers=participant)
    assert r.status_code == 200
    assert len(r.json()["items"]) <= 2
