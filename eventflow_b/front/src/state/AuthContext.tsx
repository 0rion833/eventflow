// Сессия пользователя: токен в localStorage, профиль в контексте.
import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { ApiError, api, getToken, setToken, setUnauthorizedHandler } from "../api/client";
import type { TokenResponse, User } from "../api/types";

interface AuthCtx {
  user: User | null;
  booted: boolean;
  isAdmin: boolean;
  isAuthed: boolean;
  login: (email: string, password: string) => Promise<User>;
  loginAsParticipant: (d: {
    username: string;
    email: string;
    full_name: string;
    password: string;
  }) => Promise<void>;
  loginAsOrganizer: (d: {
    org_name: string;
    email: string;
    password: string;
    invite_code?: string;
  }) => Promise<void>;
  logout: () => void;
  refresh: () => Promise<void>;
}

const Ctx = createContext<AuthCtx | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [booted, setBooted] = useState(false);

  const applyToken = useCallback((t: TokenResponse) => {
    setToken(t.access_token);
    setUser(t.user);
  }, []);

  const refresh = useCallback(async () => {
    if (!getToken()) {
      setUser(null);
      return;
    }
    try {
      setUser(await api.me());
    } catch (err) {
      // 401 — токен действительно недействителен. Сеть/5xx — сервер перезапускается.
      if (err instanceof ApiError && err.status === 401) {
        setToken(null);
        setUser(null);
      }
    }
  }, []);

  useEffect(() => {
    const token = getToken();
    if (!token) {
      setBooted(true);
      return;
    }

    let alive = true;
    const boot = async () => {
      for (let attempt = 0; attempt < 5; attempt += 1) {
        try {
          const me = await api.me();
          if (alive) setUser(me);
          return;
        } catch (err) {
          if (err instanceof ApiError && err.status === 401) {
            setToken(null);
            if (alive) setUser(null);
            return;
          }
          if (attempt < 4) {
            await new Promise((resolve) => setTimeout(resolve, 400 * (attempt + 1)));
          }
        }
      }
      // Сервер ещё поднимается: токен не удаляем, сессия восстановится после обновления.
    };

    void boot().finally(() => {
      if (alive) setBooted(true);
    });
    return () => {
      alive = false;
    };
  }, []);

  const login = useCallback(
    async (email: string, password: string): Promise<User> => {
      const t = await api.login({ email, password });
      applyToken(t);
      return t.user;
    },
    [applyToken],
  );

  const loginAsParticipant = useCallback(
    async (d: { username: string; email: string; full_name: string; password: string }) => {
      applyToken(await api.registerParticipant(d));
    },
    [applyToken],
  );

  const loginAsOrganizer = useCallback(
    async (d: { org_name: string; email: string; password: string; invite_code?: string }) => {
      applyToken(await api.registerOrganizer(d));
    },
    [applyToken],
  );

  const logout = useCallback(() => {
    setToken(null);
    setUser(null);
  }, []);

  // Глобальный 401 из любого запроса (не только me()): токен протух где-то на
  // середине сессии — разлогиниваем. Иначе каждый следующий запрос возвращал
  // 401, но пользователь оставался «в сессии» с мёртвым токеном.
  useEffect(() => {
    setUnauthorizedHandler(() => {
      setToken(null);
      setUser(null);
    });
    return () => setUnauthorizedHandler(null);
  }, []);

  const value = useMemo<AuthCtx>(
    () => ({
      user,
      booted,
      isAdmin: user?.role === "admin",
      isAuthed: Boolean(user),
      login,
      loginAsParticipant,
      loginAsOrganizer,
      logout,
      refresh,
    }),
    [user, booted, login, loginAsParticipant, loginAsOrganizer, logout, refresh],
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthCtx {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useAuth вне AuthProvider");
  return ctx;
}
