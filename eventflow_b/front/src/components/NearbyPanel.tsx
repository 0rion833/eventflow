// «Рядом со мной»: по кнопке сохраняем геопозицию на сервере и показываем
// ближайшие мероприятия + маленькую карту. Только для авторизованных.
//
// Приватность: координаты хранятся отдельно от событийных точек, организаторам
// не показываются, удаляются кнопкой «Забыть» и по TTL на сервере.
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { MyLocation, NearbyEvents } from "../api/types";
import { useAuth } from "../state/AuthContext";
import { useToast } from "../state/ToastContext";
import { EventMap } from "./EventMap";

function when(iso: string) {
  try {
    return new Date(iso).toLocaleString("ru-RU", {
      day: "2-digit",
      month: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

export function NearbyPanel() {
  const { user } = useAuth();
  const toast = useToast();
  const [location, setLocation] = useState<MyLocation | null>(null);
  const [nearby, setNearby] = useState<NearbyEvents | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [permission, setPermission] = useState<"granted" | "denied" | "prompt" | "unknown">(
    "unknown",
  );

  const loadNearby = useCallback(async () => {
    try {
      setNearby(await api.nearbyEvents(5));
    } catch {
      setNearby(null);
    }
  }, []);

  useEffect(() => {
    if (!user) return;
    if (navigator.permissions?.query) {
      navigator.permissions
        .query({ name: "geolocation" as PermissionName })
        .then((status) => {
          setPermission(status.state as "granted" | "denied" | "prompt");
          status.onchange = () =>
            setPermission(status.state as "granted" | "denied" | "prompt");
        })
        .catch(() => undefined);
    }
    let alive = true;
    api
      .myLocation()
      .then((saved) => {
        if (!alive) return;
        setLocation(saved);
        void loadNearby();
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [user, loadNearby]);

  if (!user) return null;

  const detect = () => {
    setError("");
    if (!navigator.geolocation) {
      setError("Браузер не поддерживает геолокацию.");
      return;
    }
    if (
      !window.confirm(
        "Сохранить геопозицию на сервере (до 30 дней), чтобы показывать ближайшие мероприятия? Организаторам она не видна.",
      )
    ) {
      return;
    }
    setBusy(true);
    navigator.geolocation.getCurrentPosition(
      async (position) => {
        try {
          const saved = await api.saveMyLocation(
            position.coords.latitude,
            position.coords.longitude,
            position.coords.accuracy,
          );
          setLocation(saved);
          setPermission("granted");
          await loadNearby();
          toast.success("Геопозиция сохранена — показали, что рядом");
        } catch (err) {
          setError(err instanceof Error ? err.message : "Не удалось сохранить геопозицию");
        } finally {
          setBusy(false);
        }
      },
      (err) => {
        setBusy(false);
        if (err.code === err.PERMISSION_DENIED) {
          setPermission("denied");
          setError("Доступ к геолокации запрещён. Разрешите его в настройках браузера.");
        } else {
          setError("Не удалось определить координаты. Попробуйте ещё раз.");
        }
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 },
    );
  };

  const forget = async () => {
    setBusy(true);
    setError("");
    try {
      await api.forgetMyLocation();
      setLocation(null);
      setNearby(null);
      toast.push("Геопозиция удалена", "ok");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось удалить геопозицию");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="panel" style={{ marginBottom: 18 }}>
      <div className="row between" style={{ gap: 12, alignItems: "flex-start" }}>
        <div>
          <div className="strong">Рядом со мной</div>
          <div className="muted small" style={{ marginTop: 4 }}>
            Сохраните геопозицию — покажем ближайшие мероприятия и расстояние до них.
            Организаторам она не видна.
          </div>
        </div>
        <span
          className={`badge${
            permission === "granted"
              ? " badge-ok"
              : permission === "denied"
                ? " badge-danger"
                : ""
          }`}
        >
          {permission === "granted"
            ? "гео разрешено"
            : permission === "denied"
              ? "гео запрещено"
              : permission === "prompt"
                ? "гео спросит"
                : "гео не проверено"}
        </span>
      </div>

      <div className="row" style={{ gap: 8, marginTop: 12, flexWrap: "wrap" }}>
        <button className="btn btn-primary" disabled={busy} onClick={detect}>
          {busy ? "Определяем…" : location ? "Обновить геопозицию" : "Определить, где я"}
        </button>
        {location ? (
          <button className="btn btn-ghost" disabled={busy} onClick={() => void forget()}>
            Забыть геопозицию
          </button>
        ) : null}
        {location ? (
          <span className="badge">
            сохранено: {new Date(location.updated_at).toLocaleString("ru-RU")}
          </span>
        ) : null}
      </div>

      {error ? <div className="error-box" style={{ marginTop: 10 }}>{error}</div> : null}

      {location ? (
        <div className="grid" style={{ marginTop: 14, gap: 14, gridTemplateColumns: "minmax(0,1fr) minmax(280px,360px)" }}>
          <div>
            <div className="strong" style={{ marginBottom: 8 }}>
              Ближайшие мероприятия
            </div>
            {nearby && nearby.items.length > 0 ? (
              <div className="stack">
                {nearby.items.map((item) => (
                  <Link
                    key={item.id}
                    to={`/event/${item.id}`}
                    className="side-menu-item"
                    style={{ justifyContent: "space-between" }}
                  >
                    <span>
                      <span className="strong">{item.title}</span>
                      <span className="muted small" style={{ display: "block" }}>
                        {when(item.starts_at)} · {item.address || "адрес не указан"}
                      </span>
                    </span>
                    <span className="badge badge-accent">{item.distance_km} км</span>
                  </Link>
                ))}
              </div>
            ) : (
              <div className="hint">
                Пока нет опубликованных мероприятий с координатами — рекомендации появятся,
                когда организаторы их укажут.
              </div>
            )}
          </div>
          <EventMap
            latitude={location.latitude}
            longitude={location.longitude}
            title="Вы здесь"
            height={240}
            showRouteButtons={false}
          />
        </div>
      ) : null}
    </div>
  );
}
