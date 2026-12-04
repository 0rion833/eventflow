// Команды участников: список, создание и вступление по коду.
import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { api } from "../api/client";
import type { Team } from "../api/types";
import { useAuth } from "../state/AuthContext";
import { useToast } from "../state/ToastContext";
import { EmptyState, Spinner } from "./ui";
import { IconPlus, IconUsers } from "./Icons";

export function TeamsPanel({ eventId, organizerId }: { eventId: number; organizerId?: number }) {
  const { user } = useAuth();
  const toast = useToast();
  const [teams, setTeams] = useState<Team[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(
    async () => {
      if (!user) {
        setTeams([]);
        setError("");
        setLoading(false);
        return;
      }
      let alive = true;
      setLoading(true);
      try {
        const list = await api.teams(eventId);
        if (!alive) return;
        setTeams(list);
        setError("");
      } catch (err) {
        if (!alive) return;
        setTeams([]);
        setError(err instanceof Error ? err.message : "Команды недоступны");
      } finally {
        if (alive) setLoading(false);
      }
    },
    [eventId, user],
  );

  useEffect(() => {
    void load();
  }, [load]);

  // Организатору команды участников не нужны — у него своя вкладка управления.
  if (user && organizerId === user.id) return null;

  const mine = teams.find((t) => t.is_mine) || null;

  const create = async (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    try {
      await api.createTeam(eventId, name.trim());
      setName("");
      toast.success("Команда создана");
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Не удалось создать команду");
    } finally {
      setBusy(false);
    }
  };

  const join = async (e: FormEvent) => {
    e.preventDefault();
    if (!code.trim()) return;
    setBusy(true);
    try {
      await api.joinTeam(eventId, code.trim().toUpperCase());
      setCode("");
      toast.success("Вы в команде");
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Не удалось вступить в команду");
    } finally {
      setBusy(false);
    }
  };

  const leave = async (team: Team) => {
    if (!window.confirm(`Выйти из команды «${team.name}»?`)) return;
    try {
      await api.leaveTeam(eventId, team.id);
      toast.success("Вы вышли из команды");
      await load();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Не удалось выйти из команды");
    }
  };

  return (
    <section className="panel" style={{ marginTop: 24 }}>
      <div className="row between" style={{ marginBottom: 14, alignItems: "baseline" }}>
        <div>
          <h2 style={{ fontSize: 20 }}>Команды</h2>
          <div className="muted small" style={{ marginTop: 4 }}>
            Объединитесь с другими участниками — код команды передайте тем, кого зовёте.
          </div>
        </div>
        <span className="badge">
          <IconUsers size={12} /> {teams.length}
        </span>
      </div>

      {!user ? (
        <div className="muted small">Войдите, чтобы создавать команды и вступать по коду.</div>
      ) : loading ? (
        <Spinner label="Загружаем команды…" />
      ) : error ? (
        <div className="muted small">{error}</div>
      ) : (
        <>
          {mine ? (
            <div
              className="card"
              style={{ background: "var(--surface-2)", marginBottom: 16, padding: 16 }}
            >
              <div className="row between" style={{ alignItems: "baseline" }}>
                <div>
                  <div className="strong">{mine.name}</div>
                  <div className="muted small">
                    {mine.member_count} {mine.member_count === 1 ? "участник" : "участников"}
                    {mine.my_role === "captain" ? " · вы капитан" : ""}
                  </div>
                </div>
                {mine.join_code ? (
                  <span className="badge mono" title="Код для вступления">
                    {mine.join_code}
                  </span>
                ) : null}
              </div>

              <div className="row" style={{ gap: 6, flexWrap: "wrap", marginTop: 12 }}>
                {mine.members.map((m) => (
                  <span key={m.user_id} className="badge">
                    {m.full_name}
                    {m.role === "captain" ? " · капитан" : ""}
                  </span>
                ))}
              </div>

              <button
                className="btn btn-ghost btn-sm"
                style={{ marginTop: 12 }}
                onClick={() => void leave(mine)}
              >
                Выйти из команды
              </button>
            </div>
          ) : (
            <div className="grid grid-2" style={{ marginBottom: 16 }}>
              <form className="card" onSubmit={create} style={{ padding: 16 }}>
                <div className="strong" style={{ marginBottom: 8 }}>
                  Создать команду
                </div>
                <input
                  className="input"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Название команды"
                  maxLength={60}
                  minLength={2}
                />
                <button
                  className="btn btn-primary btn-sm"
                  style={{ marginTop: 10 }}
                  disabled={busy || !name.trim()}
                >
                  <IconPlus size={14} /> Создать
                </button>
              </form>

              <form className="card" onSubmit={join} style={{ padding: 16 }}>
                <div className="strong" style={{ marginBottom: 8 }}>
                  Вступить по коду
                </div>
                <input
                  className="input mono"
                  value={code}
                  onChange={(e) => setCode(e.target.value.toUpperCase())}
                  placeholder="ABC123"
                  maxLength={12}
                />
                <button
                  className="btn btn-primary btn-sm"
                  style={{ marginTop: 10 }}
                  disabled={busy || code.trim().length < 4}
                >
                  Вступить
                </button>
              </form>
            </div>
          )}

          {teams.length === 0 ? (
            <EmptyState
              icon="🤝"
              title="Команд пока нет"
              text="Создайте первую — остальные присоединятся по коду."
            />
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Команда</th>
                    <th>Участники</th>
                    <th>Капитан</th>
                  </tr>
                </thead>
                <tbody>
                  {teams.map((team) => {
                    const captain = team.members.find((m) => m.role === "captain");
                    return (
                      <tr key={team.id}>
                        <td className="strong">
                          {team.name}
                          {team.is_mine ? <span className="badge badge-accent" style={{ marginLeft: 8 }}>моя</span> : null}
                        </td>
                        <td className="mono">{team.member_count}</td>
                        <td className="muted">{captain?.full_name || "—"}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </section>
  );
}
