// Карта мероприятия: 2D-схема и 3D-спутник (переключатель).
//
// Используется Яндекс JavaScript API. Ключ берётся из front/.env:
//   VITE_YANDEX_MAPS_API_KEY=...
// Без ключа показываем координаты и подсказку — сайт не ломается.
import { useEffect, useMemo, useRef, useState } from "react";

declare global {
  interface Window {
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    ymaps?: any;
  }
}

const API_KEY = (import.meta.env.VITE_YANDEX_MAPS_API_KEY as string | undefined)?.trim();

type Mode = "2d" | "3d";

export interface MapPoint {
  latitude: number;
  longitude: number;
  label: string;
  hint?: string;
}

let loader: Promise<any> | null = null;

function loadYmaps(): Promise<any> {
  if (window.ymaps?.Map) return Promise.resolve(window.ymaps);
  if (loader) return loader;
  loader = new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.id = "ymaps-api";
    script.src = `https://api-maps.yandex.ru/2.1/?apikey=${encodeURIComponent(API_KEY || "")}&lang=ru_RU`;
    script.onload = () => {
      if (!window.ymaps) {
        reject(new Error("Яндекс.Карты не инициализировались"));
        return;
      }
      window.ymaps.ready(() => resolve(window.ymaps));
    };
    script.onerror = () => reject(new Error("Не удалось загрузить Яндекс.Карты"));
    document.head.appendChild(script);
  });
  return loader;
}

export function EventMap({
  latitude,
  longitude,
  title,
  points = [],
  height = 320,
  origin = null,
  showRouteButtons = true,
}: {
  latitude: number | null | undefined;
  longitude: number | null | undefined;
  title?: string;
  points?: MapPoint[];
  height?: number;
  /** Откуда строить маршрут (сохранённая геопозиция пользователя). */
  origin?: { latitude: number; longitude: number } | null;
  showRouteButtons?: boolean;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const mapRef = useRef<any>(null);
  // На телефоне по умолчанию лёгкая 2D-схема; 3D (спутник) включается вручную.
  // Режим экономии трафика (saveData) тоже стартует с 2D.
  const [mode, setMode] = useState<Mode>(() =>
    typeof window !== "undefined" &&
    (window.matchMedia("(max-width: 900px)").matches ||
      Boolean((navigator as unknown as { connection?: { saveData?: boolean } }).connection?.saveData))
      ? "2d"
      : "3d",
  );
  const [isMobile, setIsMobile] = useState<boolean>(() =>
    typeof window !== "undefined" && window.matchMedia("(max-width: 900px)").matches,
  );
  const [visible, setVisible] = useState(false);
  const [error, setError] = useState("");

  const pointsKey = useMemo(() => JSON.stringify(points), [points]);
  const hasCoords = latitude != null && longitude != null;

  useEffect(() => {
    const mq = window.matchMedia("(max-width: 900px)");
    const onChange = () => setIsMobile(mq.matches);
    mq.addEventListener?.("change", onChange);
    return () => mq.removeEventListener?.("change", onChange);
  }, []);

  // Ленивая инициализация: не грузим карту и тайлы, пока блок не показался.
  useEffect(() => {
    const node = containerRef.current;
    if (!node || !API_KEY || !hasCoords || visible) return;
    if (!("IntersectionObserver" in window)) {
      setVisible(true);
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setVisible(true);
          observer.disconnect();
        }
      },
      { rootMargin: "200px" },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, [hasCoords, visible]);

  useEffect(() => {
    if (!API_KEY || !hasCoords || !visible) return;
    let alive = true;
    loadYmaps()
      .then((ymaps) => {
        if (!alive || !containerRef.current) return;
        try {
          mapRef.current?.destroy?.();
        } catch {
          /* старая карта уже уничтожена */
        }
        const map = new ymaps.Map(containerRef.current, {
          center: [latitude, longitude],
          zoom: 15,
          // На телефоне меньше контролов — меньше работы при отрисовке.
          controls: isMobile ? ["zoomControl"] : ["zoomControl", "fullscreenControl"],
          type: mode === "2d" ? "yandex#map" : "yandex#satellite",
        });
        mapRef.current = map;

        map.geoObjects.add(
          new ymaps.Placemark(
            [latitude, longitude],
            {
              balloonContent: title || "Мероприятие",
              hintContent: title || "Мероприятие",
            },
            { preset: "islands#blueDotIcon" },
          ),
        );
        const extra = JSON.parse(pointsKey) as MapPoint[];
        extra.forEach((point) => {
          map.geoObjects.add(
            new ymaps.Placemark(
              [point.latitude, point.longitude],
              { balloonContent: point.label, hintContent: point.hint || point.label },
              { preset: "islands#orangeDotIcon" },
            ),
          );
        });
        if (extra.length > 0) {
          map.setBounds(map.geoObjects.getBounds(), { checkZoomRange: true, zoomMargin: 40 });
        }
      })
      .catch((e) => alive && setError(e instanceof Error ? e.message : "Карта недоступна"));

    return () => {
      alive = false;
      try {
        mapRef.current?.destroy?.();
      } catch {
        /* ignore */
      }
      mapRef.current = null;
    };
    // mode меняется отдельным эффектом через setType, без пересоздания карты.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [latitude, longitude, title, pointsKey, hasCoords, visible, isMobile]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map?.setType) return;
    map.setType(mode === "2d" ? "yandex#map" : "yandex#satellite");
  }, [mode]);

  // На телефоне карта ниже — меньше пикселей на отрисовку.
  const mapHeight = isMobile ? Math.min(height, 240) : height;

  const venueUrl = `https://yandex.ru/maps/?text=${latitude},${longitude}`;  const routeUrl = (rtt: string, fromLat: number, fromLon: number) =>
    `https://yandex.ru/maps/?rtext=${fromLat},${fromLon}~${latitude},${longitude}&rtt=${rtt}`;
  const openUrl = (url: string) => {
    const win = window.open(url, "_blank", "noopener,noreferrer");
    if (!win) window.location.href = url;
  };
  const openRoute = (rtt: string) => {
    if (origin) {
      openUrl(routeUrl(rtt, origin.latitude, origin.longitude));
      return;
    }
    if (!navigator.geolocation) {
      openUrl(venueUrl);
      return;
    }
    // Без сохранённой точки спросим браузер один раз — только для маршрута.
    navigator.geolocation.getCurrentPosition(
      (position) =>
        openUrl(routeUrl(rtt, position.coords.latitude, position.coords.longitude)),
      () => openUrl(venueUrl),
      { timeout: 8000, maximumAge: 60000 },
    );
  };

  if (!hasCoords) {
    return (
      <div className="panel" style={{ padding: 16 }}>
        <div className="strong">Карта</div>
        <div className="muted small" style={{ marginTop: 4 }}>
          Координаты площадки не заданы. Организатор может указать их в настройках мероприятия.
        </div>
      </div>
    );
  }

  if (!API_KEY) {
    return (
      <div className="panel" style={{ padding: 16 }}>
        <div className="strong">Карта</div>
        <div className="muted small" style={{ marginTop: 4 }}>
          Координаты: {latitude.toFixed(5)}, {longitude.toFixed(5)}
        </div>
        <div className="hint" style={{ marginTop: 6 }}>
          Добавьте <span className="mono">VITE_YANDEX_MAPS_API_KEY</span> в env фронтенда,
          чтобы включить карту 2D/3D.
        </div>
      </div>
    );
  }

  return (
    <div className="panel" style={{ padding: 12 }}>
      <div className="row between" style={{ marginBottom: 8 }}>
        <div className="strong">Карта</div>
        <div className="row" style={{ gap: 6 }}>
          <button
            type="button"
            className={`btn btn-sm ${mode === "2d" ? "btn-primary" : "btn-ghost"}`}
            onClick={() => setMode("2d")}
          >
            2D
          </button>
          <button
            type="button"
            className={`btn btn-sm ${mode === "3d" ? "btn-primary" : "btn-ghost"}`}
            onClick={() => setMode("3d")}
            title={isMobile ? "Спутник: тяжелее для телефона" : "Спутниковый режим"}
          >
            3D
          </button>
        </div>
      </div>

      {showRouteButtons ? (
        <div className="row" style={{ gap: 6, marginBottom: 8, flexWrap: "wrap" }}>
          <span className="muted small">Как добраться:</span>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => openRoute("pd")}>
            Пешком
          </button>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => openRoute("mt")}>
            Транспорт
          </button>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => openRoute("auto")}>
            Авто
          </button>
          <span className="hint">
            маршрут откроется в Яндекс.Картах: автобус, метро или пешая часть
          </span>
        </div>
      ) : null}

      {error ? <div className="error-box" style={{ marginBottom: 8 }}>{error}</div> : null}
      <div
        ref={containerRef}
        style={{ height: mapHeight, width: "100%", borderRadius: 10, overflow: "hidden" }}
      />
      <div className="hint" style={{ marginTop: 6 }}>
        3D — спутниковый режим карты. Маркер — площадка мероприятия.
      </div>
    </div>
  );
}
