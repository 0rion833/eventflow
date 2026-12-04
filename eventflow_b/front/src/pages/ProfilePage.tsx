// Профиль: аватар, описание аккаунта и соцсети. Свой профиль можно
// редактировать, чужой открывается по спец-ID из комментариев.
import type { FormEvent } from "react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api/client";
import type { UserProfilePublic } from "../api/types";
import { useAuth } from "../state/AuthContext";
import { useToast } from "../state/ToastContext";
import { THEMES, getTheme, setTheme, subscribeTheme } from "../state/theme";
import type { Theme } from "../state/theme";
import { EmptyState, Field, PageHead, Spinner } from "../components/ui";
import { QrModal } from "../components/QrModal";
import {
  IconCalendar,
  IconEdit,
  IconLink,
  IconQr,
  IconShield,
  IconUpload,
  IconUser,
} from "../components/Icons";

function initials(name?: string | null) {
  const source = (name || "").trim();
  if (!source) return "EF";
  return source
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}

function socialLinks(profile: UserProfilePublic) {
  const links: { label: string; href: string }[] = [];
  if (profile.website) links.push({ label: "Сайт", href: profile.website });
  if (profile.telegram) {
    const handle = profile.telegram.replace(/^@/, "");
    links.push({ label: `Telegram @${handle}`, href: `https://t.me/${handle}` });
  }
  if (profile.vk) links.push({ label: "ВКонтакте", href: profile.vk });
  if (profile.github) links.push({ label: "GitHub", href: profile.github });
  return links;
}

export function ProfilePage() {
  const { code } = useParams();
  const { user, isAdmin, refresh } = useAuth();
  const toast = useToast();
  const [profile, setProfile] = useState<UserProfilePublic | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(false);
  const [qr, setQr] = useState(false);
  const aliveRef = useRef(true);

  const isOwn = !code;
  const targetCode = code || user?.public_code || "";

  const load = useCallback(async () => {
    if (!targetCode) {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const p = await api.publicProfile(targetCode);
      if (!aliveRef.current) return;
      setProfile(p);
      setError("");
    } catch (e) {
      if (!aliveRef.current) return;
      setError(e instanceof Error ? e.message : "Профиль не найден");
    } finally {
      if (aliveRef.current) setLoading(false);
    }
  }, [targetCode]);

  useEffect(() => {
    aliveRef.current = true;
    void load();
    return () => {
      // Защита от setState после размонтирования: быстрый переход со страницы
      // профиля не должен «затирать» свежие данные чужим ответом.
      aliveRef.current = false;
    };
  }, [load]);

  if (loading) return <Spinner label="Открываем профиль…" />;

  if (error || !profile) {
    return (
      <EmptyState
        icon="🙂"
        title="Профиль не найден"
        text={error || "Такого спец-ID нет в EventFlow."}
        action={
          <Link to="/program" className="btn btn-ghost">
            К программе
          </Link>
        }
      />
    );
  }

  const links = socialLinks(profile);
  const name = profile.full_name || profile.username;

  return (
    <div>
      <PageHead
        eyebrow={isOwn ? "Мой профиль" : "Профиль участника"}
        title={name}
        lead={profile.bio || undefined}
        actions={
          <>
            {isOwn ? (
              <>
                {!isAdmin ? (
                  <button className="btn btn-ghost" onClick={() => setQr(true)}>
                    <IconQr size={16} /> QR-визитка
                  </button>
                ) : null}
                <button className="btn btn-primary" onClick={() => setEditing((v) => !v)}>
                  <IconEdit size={16} /> {editing ? "Свернуть" : "Редактировать"}
                </button>
              </>
            ) : null}
          </>
        }
      />

      <div className="profile-layout">
        <div className="profile-card">
          <div className="profile-avatar">
            {profile.avatar_url ? (
              <img src={profile.avatar_url} alt={name} />
            ) : (
              <span>{initials(name)}</span>
            )}
          </div>

          <div className="profile-badges">
            {profile.role === "admin" ? (
              <span className="badge badge-accent">
                <IconShield size={12} /> Организатор
              </span>
            ) : (
              <span className="badge">
                <IconUser size={12} /> Участник
              </span>
            )}
            {profile.organizer_plus ? <span className="badge badge-plus">Организатор+</span> : null}
            {profile.public_code ? <span className="badge mono">{profile.public_code}</span> : null}
          </div>

          <div className="profile-stats">
            <div>
              <div className="stat-value">{profile.events_count}</div>
              <div className="stat-label">мероприятий</div>
            </div>
            <div>
              <div className="stat-value">{profile.created_at ? new Date(profile.created_at).getFullYear() : "—"}</div>
              <div className="stat-label">в EventFlow с</div>
            </div>
          </div>

          {links.length ? (
            <div className="profile-socials">
              {links.map((link) => (
                <a key={link.label} href={link.href} target="_blank" rel="noreferrer" className="profile-social">
                  <IconLink size={14} /> {link.label}
                </a>
              ))}
            </div>
          ) : (
            <div className="muted small">Соцсети пока не указаны.</div>
          )}

          {profile.org_name ? (
            <div className="profile-org">
              <IconCalendar size={14} /> {profile.org_name}
            </div>
          ) : null}
        </div>

        <div className="stack">
          {editing && isOwn ? (
            <ProfileEditor
              profile={profile}
              isAdmin={isAdmin}
              onSaved={async () => {
                setEditing(false);
                await refresh();
                await load();
                toast.success("Профиль сохранён");
              }}
            />
          ) : (
            <div className="panel">
              <h3 style={{ marginBottom: 10, fontSize: 17 }}>О профиле</h3>
              <p className="muted" style={{ whiteSpace: "pre-wrap" }}>
                {profile.bio || "Описание пока не заполнено. Расскажите о себе — это видят участники."}
              </p>
              <div className="divider" />
              <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
                <Link to="/program" className="btn btn-ghost btn-sm">
                  Программа
                </Link>
                {isOwn ? (
                  <Link to="/schedule" className="btn btn-ghost btn-sm">
                    Моя программа
                  </Link>
                ) : null}
                {isOwn && isAdmin ? (
                  <Link to="/admin" className="btn btn-ghost btn-sm">
                    Мои мероприятия
                  </Link>
                ) : null}
              </div>
            </div>
          )}

          {isOwn ? <ThemePanel /> : null}

          <div className="panel">
            <h3 style={{ marginBottom: 10, fontSize: 17 }}>Как найти профиль</h3>
            <div className="muted small">
              Публичная ссылка использует спец-ID, а не внутренний номер и не почту.
            </div>
            <div className="code-block" style={{ marginTop: 10 }}>
              {`${window.location.origin}${window.location.pathname}#/profile/${profile.public_code || "EF-XXXXXX"}`}
            </div>
          </div>
        </div>
      </div>

      {qr ? <QrModal title="QR-визитка профиля" subtitle={profile.public_code || undefined} onClose={() => setQr(false)} /> : null}
    </div>
  );
}

function ProfileEditor({
  profile,
  isAdmin,
  onSaved,
}: {
  profile: UserProfilePublic;
  isAdmin: boolean;
  onSaved: () => Promise<void>;
}) {
  const toast = useToast();
  const [fullName, setFullName] = useState(profile.full_name || "");
  const [orgName, setOrgName] = useState(profile.org_name || "");
  const [avatarUrl, setAvatarUrl] = useState(profile.avatar_url || "");
  const [bio, setBio] = useState(profile.bio || "");
  const [website, setWebsite] = useState(profile.website || "");
  const [telegram, setTelegram] = useState(profile.telegram || "");
  const [vk, setVk] = useState(profile.vk || "");
  const [github, setGithub] = useState(profile.github || "");
  const [busy, setBusy] = useState(false);
  const [busyAvatar, setBusyAvatar] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.updateProfile({
        full_name: fullName.trim() || null,
        org_name: isAdmin ? orgName.trim() || null : undefined,
        avatar_url: avatarUrl.trim() || null,
        bio: bio.trim() || null,
        website: website.trim() || null,
        telegram: telegram.trim() || null,
        vk: vk.trim() || null,
        github: github.trim() || null,
      });
      await onSaved();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Не удалось сохранить профиль");
    } finally {
      setBusy(false);
    }
  };

  const uploadAvatar = async (file: File) => {
    setBusyAvatar(true);
    try {
      const dataUrl = await resizeAvatar(file);
      const updated = await api.uploadAvatar(dataUrl);
      setAvatarUrl(updated.avatar_url || "");
      await onSaved();
      toast.success("Аватар обновлён");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Не удалось загрузить аватар");
    } finally {
      setBusyAvatar(false);
    }
  };

  return (
    <form className="panel" onSubmit={submit}>
      <h3 style={{ marginBottom: 14, fontSize: 17 }}>Редактирование профиля</h3>
      <Field label="Имя">
        <input className="input" value={fullName} onChange={(e) => setFullName(e.target.value)} maxLength={120} />
      </Field>
      {isAdmin ? (
        <Field label="Организация">
          <input className="input" value={orgName} onChange={(e) => setOrgName(e.target.value)} maxLength={120} />
        </Field>
      ) : null}
      <Field label="Аватар" hint="Ссылка http(s) или загрузите фото — уменьшится до 256×256">
        <div className="row" style={{ gap: 8 }}>
          <input
            className="input"
            value={avatarUrl}
            onChange={(e) => setAvatarUrl(e.target.value)}
            placeholder="https://…/avatar.png"
            maxLength={800}
            style={{ minWidth: 0 }}
          />
          <label className="btn btn-ghost" style={{ cursor: "pointer", flex: "0 0 auto" }}>
            <IconUpload size={16} /> {busyAvatar ? "…" : "Фото"}
            <input
              type="file"
              accept="image/png,image/jpeg,image/webp"
              style={{ display: "none" }}
              disabled={busyAvatar}
              onChange={(e) => {
                const file = e.target.files?.[0];
                e.target.value = "";
                if (file) void uploadAvatar(file);
              }}
            />
          </label>
        </div>
      </Field>
      <Field label="Описание">
        <textarea
          className="textarea"
          value={bio}
          onChange={(e) => setBio(e.target.value)}
          maxLength={600}
          placeholder="Чем занимаетесь, что любите, какие мероприятия посещаете"
        />
      </Field>
      <div className="field-row">
        <Field label="Сайт">
          <input className="input" value={website} onChange={(e) => setWebsite(e.target.value)} maxLength={255} />
        </Field>
        <Field label="Telegram" hint="Без @ или со ссылкой">
          <input className="input" value={telegram} onChange={(e) => setTelegram(e.target.value)} maxLength={120} />
        </Field>
      </div>
      <div className="field-row">
        <Field label="ВКонтакте">
          <input className="input" value={vk} onChange={(e) => setVk(e.target.value)} maxLength={255} placeholder="https://vk.com/…" />
        </Field>
        <Field label="GitHub">
          <input className="input" value={github} onChange={(e) => setGithub(e.target.value)} maxLength={120} placeholder="username" />
        </Field>
      </div>
      <div className="row" style={{ justifyContent: "flex-end" }}>
        <button className="btn btn-primary" disabled={busy}>
          {busy ? "Сохраняем…" : "Сохранить профиль"}
        </button>
      </div>
    </form>
  );
}

/** Выбор темы: цвета и фон меняются сразу, выбор живёт в localStorage. */
function ThemePanel() {
  const [theme, setThemeState] = useState<Theme>(() => getTheme());

  useEffect(() => subscribeTheme(setThemeState), []);

  return (
    <div className="panel">
      <h3 style={{ marginBottom: 6, fontSize: 17 }}>Тема оформления</h3>
      <div className="muted small" style={{ marginBottom: 12 }}>
        Меняет цвета и фон всего сайта. Выбор сохраняется в этом браузере.
      </div>
      <div className="theme-grid">
        {THEMES.map((item) => (
          <button
            key={item.id}
            type="button"
            className={`theme-card${theme === item.id ? " active" : ""}`}
            onClick={() => {
              setTheme(item.id);
              setThemeState(item.id);
            }}
          >
            <span className="theme-swatch" style={{ background: item.swatch }} />
            <span className="theme-name">{item.name}</span>
            <span className="theme-hint">{item.hint}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

/** Уменьшить фото до 256×256 и отдать JPEG data-URL — сервер примет его целиком. */
function resizeAvatar(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    if (!file.type.startsWith("image/")) {
      reject(new Error("Выберите картинку"));
      return;
    }
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Не удалось прочитать файл"));
    reader.onload = () => {
      const image = new Image();
      image.onerror = () => reject(new Error("Файл не похож на картинку"));
      image.onload = () => {
        const size = 256;
        const canvas = document.createElement("canvas");
        canvas.width = size;
        canvas.height = size;
        const ctx = canvas.getContext("2d");
        if (!ctx) {
          reject(new Error("Браузер не поддерживает canvas"));
          return;
        }
        const scale = Math.max(size / image.width, size / image.height);
        const width = image.width * scale;
        const height = image.height * scale;
        ctx.drawImage(image, (size - width) / 2, (size - height) / 2, width, height);
        resolve(canvas.toDataURL("image/jpeg", 0.85));
      };
      image.src = String(reader.result);
    };
    reader.readAsDataURL(file);
  });
}
