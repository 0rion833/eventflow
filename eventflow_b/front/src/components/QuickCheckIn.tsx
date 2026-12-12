// QR-вход: локальное распознавание QR камерой + проверка существующим API.
// Серверная проверка, права и отметка посещения остаются без изменений.
import { useCallback, useEffect, useRef, useState } from "react";
import jsQR from "jsqr";
import { api } from "../api/client";
import type { CheckInResult } from "../api/types";
import { useToast } from "../state/ToastContext";
import { IconCheck, IconQr, IconX } from "./Icons";

export function QuickCheckIn({
  eventId,
  compact = false,
  initialToken,
}: {
  eventId: number;
  compact?: boolean;
  initialToken?: string;
}) {
  const toast = useToast();
  const [token, setToken] = useState(initialToken ?? "");
  const [result, setResult] = useState<CheckInResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [cameraOn, setCameraOn] = useState(false);
  const [cameraBusy, setCameraBusy] = useState(false);
  const [cameraError, setCameraError] = useState("");
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const frameRef = useRef<number | null>(null);
  const busyRef = useRef(false);
  const autoRef = useRef(false);

  const stopCamera = useCallback((updateState = true) => {
    if (frameRef.current !== null) cancelAnimationFrame(frameRef.current);
    frameRef.current = null;
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    if (videoRef.current) videoRef.current.srcObject = null;
    if (updateState) setCameraOn(false);
  }, []);

  const check = useCallback(
    async (raw: string) => {
      const value = raw.trim();
      if (!value || busyRef.current) return;
      busyRef.current = true;
      setBusy(true);
      try {
        // Верификация токена остаётся на backend через прежний endpoint.
        const res = await api.eventCheckIn(eventId, value);
        setResult(res);
        setToken("");
        if (res.present) toast.success(`${res.user?.full_name || "Участник"} — ЕСТЬ`);
        else toast.push(res.status, "info");
      } catch (err) {
        setResult(null);
        toast.error(err instanceof Error ? err.message : "Токен не подошёл");
      } finally {
        busyRef.current = false;
        setBusy(false);
      }
    },
    [eventId, toast],
  );

  const scanFrame = useCallback(() => {
    const video = videoRef.current;
    const canvas = canvasRef.current;
    if (!video || !canvas || video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA) {
      frameRef.current = requestAnimationFrame(scanFrame);
      return;
    }

    const sourceWidth = video.videoWidth;
    const sourceHeight = video.videoHeight;
    if (!sourceWidth || !sourceHeight) {
      frameRef.current = requestAnimationFrame(scanFrame);
      return;
    }

    // Ограничиваем ширину кадра: распознавание не должно грузить телефон лишней работой.
    const scale = Math.min(1, 720 / sourceWidth);
    const width = Math.max(1, Math.round(sourceWidth * scale));
    const height = Math.max(1, Math.round(sourceHeight * scale));
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }

    const context = canvas.getContext("2d", { willReadFrequently: true });
    if (context) {
      context.drawImage(video, 0, 0, width, height);
      const frame = context.getImageData(0, 0, width, height);
      const code = jsQR(frame.data, frame.width, frame.height, {
        inversionAttempts: "dontInvert",
      });
      if (code?.data && !busyRef.current) {
        stopCamera();
        void check(code.data);
        return;
      }
    }

    frameRef.current = requestAnimationFrame(scanFrame);
  }, [check, stopCamera]);

  const startCamera = async () => {
    setCameraError("");
    if (cameraBusy || cameraOn) return;

    if (!window.isSecureContext) {
      setCameraError("Браузер разрешает камеру только на HTTPS или localhost. Можно использовать ручной ввод кода ниже.");
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraError("Этот браузер не предоставляет доступ к камере. Используйте ручной ввод QR-кода.");
      return;
    }

    setCameraBusy(true);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: {
          facingMode: { ideal: "environment" },
          width: { ideal: 1280 },
          height: { ideal: 720 },
        },
      });
      streamRef.current = stream;
      const video = videoRef.current;
      if (!video) {
        stream.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
        return;
      }
      video.srcObject = stream;
      await video.play();
      setCameraOn(true);
      frameRef.current = requestAnimationFrame(scanFrame);
    } catch (err) {
      stopCamera();
      const name = err instanceof DOMException ? err.name : "";
      setCameraError(
        name === "NotAllowedError"
          ? "Доступ к камере запрещён. Разрешите его в настройках браузера или введите код вручную."
          : err instanceof Error
            ? err.message
            : "Не удалось открыть камеру. Используйте ручной ввод кода.",
      );
    } finally {
      setCameraBusy(false);
    }
  };

  useEffect(() => {
    if (autoRef.current || !initialToken) return;
    autoRef.current = true;
    void check(initialToken);
  }, [initialToken, check]);

  useEffect(() => {
    return () => stopCamera(false);
  }, [stopCamera]);

  const state = result ? (result.present ? "yes" : "no") : "idle";

  return (
    <div className={`quick-checkin${compact ? " compact" : ""}`}>
      <div className="row between" style={{ marginBottom: 12 }}>
        <div>
          <div className="eyebrow">QR-вход</div>
          <h3 style={{ fontSize: 18 }}>Сканирование QR</h3>
        </div>
        <span className="badge">
          <IconQr size={12} /> сканер
        </span>
      </div>

      <div className={`checkin-result checkin-${state}`} aria-live="polite">
        <div className="checkin-verdict">
          {state === "yes" ? "ЕСТЬ" : state === "no" ? "НЕТ" : "—"}
        </div>
        <div className="checkin-person">
          {result?.user ? (
            <>
              <span className="strong">{result.user.full_name}</span>
              <span className="tiny mono faint">{result.user.public_id}</span>
            </>
          ) : (
            <span className="muted small">{result?.status || "Наведите камеру на QR участника"}</span>
          )}
        </div>
        {result ? (
          <div className={`checkin-note ${result.present ? "ok" : "danger"}`}>
            {result.present ? <IconCheck size={15} /> : <IconX size={15} />} {result.status}
          </div>
        ) : null}
      </div>

      <div className="camera-scanner" style={{ marginTop: 14 }}>
        <div className={`camera-viewport${cameraOn ? " is-live" : ""}`}>
          <video
            ref={videoRef}
            className="camera-preview"
            playsInline
            muted
            aria-label="Изображение с камеры для распознавания QR-кода"
            style={{ display: cameraOn ? "block" : "none" }}
          />
          {cameraOn ? (
            <div className="camera-guide" aria-hidden="true">
              <span className="camera-guide-line" />
            </div>
          ) : (
            <div className="camera-placeholder">
              <IconQr size={25} />
              <span>Камера не запущена</span>
            </div>
          )}
        </div>
        <canvas ref={canvasRef} hidden />
        {cameraOn ? (
          <button type="button" className="btn btn-ghost btn-block" onClick={() => stopCamera()}>
            Остановить камеру
          </button>
        ) : (
          <button
            type="button"
            className="btn btn-primary btn-block"
            disabled={cameraBusy}
            onClick={() => void startCamera()}
          >
            <IconQr size={15} /> {cameraBusy ? "Открываем камеру…" : "Сканировать камерой"}
          </button>
        )}
        {cameraError ? (
          <div className="error-box" role="alert" style={{ marginTop: 9 }}>
            {cameraError}
          </div>
        ) : null}
        <div className="hint" style={{ marginTop: 8 }}>
          Нужны HTTPS и разрешение браузера. Камера распознаёт QR локально, а проверку кода выполняет сервер.
        </div>
      </div>

      <div className="row" style={{ gap: 8, marginTop: 12 }}>
        <input
          className="input mono"
          value={token}
          onChange={(e) => {
            const value = e.target.value;
            setToken(value.includes(".") ? value : value.toUpperCase());
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter") void check(token);
          }}
          placeholder="Или введите код вручную"
          aria-label="Код из QR"
        />
        <button
          type="button"
          className="btn btn-ghost"
          disabled={busy || !token.trim()}
          onClick={() => void check(token)}
        >
          <IconCheck size={16} /> {busy ? "Проверяем…" : "Проверить"}
        </button>
      </div>
    </div>
  );
}
