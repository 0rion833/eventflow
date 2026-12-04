// QR-код участника: билет на активность или визитка профиля.
//
// Показываем SVG: он масштабируется без размытия и читается камерой с любого
// экрана. PNG — запасной вариант, если SVG-эндпоинт недоступен.
import { useEffect, useState } from "react";
import { api } from "../api/client";
import { Modal } from "./ui";
import { useToast } from "../state/ToastContext";
import { IconDownload } from "./Icons";

export function QrModal({
  activityId,
  title,
  subtitle,
  onClose,
}: {
  activityId?: number;
  title: string;
  subtitle?: string;
  onClose: () => void;
}) {
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");
  const [code, setCode] = useState("");
  const [format, setFormat] = useState<"svg" | "png">("svg");
  // Если браузер всё же не смог отрисовать SVG — принудительно берём PNG.
  const [forcePng, setForcePng] = useState(false);
  const toast = useToast();

  useEffect(() => {
    let alive = true;
    let revoked = "";

    const load = async () => {
      // 1) SVG — чёткий на любом экране (пропускаем, если уже не отрисовался).
      if (!forcePng) {
        try {
          const svg = activityId ? await api.qrSvg(activityId) : await api.profileQrSvg();
          if (!alive) {
            URL.revokeObjectURL(svg);
            return;
          }
          revoked = svg;
          setFormat("svg");
          setUrl(svg);
          return;
        } catch {
          /* пробуем PNG */
        }
      }
      // 2) PNG — запасной вариант.
      try {
        const blobUrl = activityId
          ? await api.qrImage(activityId)
          : URL.createObjectURL(await api.profileQrImage());
        if (!alive) {
          URL.revokeObjectURL(blobUrl);
          return;
        }
        revoked = blobUrl;
        setFormat("png");
        setUrl(blobUrl);
      } catch (e) {
        if (alive) setError(e instanceof Error ? e.message : "QR недоступен");
      }
    };

    void load();
    if (!activityId) {
      api
        .profileQr()
        .then((info) => alive && setCode(info.public_code))
        .catch(() => undefined);
    }

    return () => {
      alive = false;
      if (revoked) URL.revokeObjectURL(revoked);
    };
  }, [activityId, forcePng]);

  const save = () => {
    if (!url) return;
    const a = document.createElement("a");
    a.href = url;
    a.download = activityId
      ? `eventflow-ticket-${activityId}.${format}`
      : `eventflow-badge-${code || "qr"}.${format}`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    toast.success(`Сохранено (${format.toUpperCase()})`);
  };

  return (
    <Modal title={title} subtitle={subtitle} onClose={onClose}>
      {error ? <div className="error-box">{error}</div> : null}

      {!error && !url ? (
        <div
          className="skeleton"
          style={{ height: 300, margin: "0 auto", maxWidth: 300, borderRadius: 18 }}
        />
      ) : null}

      {url ? (
        <div className="qr-frame">
          <img
            className="qr-image"
            src={url}
            alt="QR-код"
            onError={() => {
              if (!forcePng) {
                setUrl("");
                setForcePng(true);
              }
            }}
          />
        </div>
      ) : null}

      {code ? (
        <div className="code-block" style={{ marginTop: 14, textAlign: "center" }}>
          {code}
        </div>
      ) : null}

      <div className="hint" style={{ textAlign: "center", marginTop: 12 }}>
        Покажите QR организатору — откроется проверка «ЕСТЬ / НЕТ».
      </div>

      <div className="row" style={{ marginTop: 18, justifyContent: "flex-end", gap: 8 }}>
        <button className="btn btn-ghost" onClick={onClose}>
          Закрыть
        </button>
        <button className="btn btn-primary" onClick={save} disabled={!url}>
          <IconDownload size={16} /> Сохранить {format.toUpperCase()}
        </button>
      </div>
    </Modal>
  );
}
