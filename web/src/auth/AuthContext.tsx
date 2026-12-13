import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

import { api, ApiError, setCsrfToken, setSessionChangedHandler, setUnauthorizedHandler } from "../api/client";
import type { SessionInfo, User } from "../api/types";

interface AuthState {
  /** undefined while the first /me check runs, null when nobody is logged in. */
  user: User | null | undefined;
  login: (email: string, password: string) => Promise<User>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null | undefined>(undefined);

  const start = useCallback((session: SessionInfo) => {
    setCsrfToken(session.csrf_token);
    setUser(session.user);
    return session.user;
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setCsrfToken("");
      setUser(null);
    });
    // Reload who is logged in; the failed action can then be tried again.
    setSessionChangedHandler(() => {
      api.me().then(start).catch(() => setUser(null));
    });
    api
      .me()
      .then(start)
      .catch(() => setUser(null));
  }, [start]);

  const login = useCallback(
    async (email: string, password: string) => start(await api.login(email, password)),
    [start],
  );

  const logout = useCallback(async () => {
    try {
      await api.logout();
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 401)) throw error;
    }
    setCsrfToken("");
    setUser(null);
  }, []);

  return <AuthContext.Provider value={{ user, login, logout }}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const state = useContext(AuthContext);
  if (!state) throw new Error("useAuth must be used inside AuthProvider");
  return state;
}

/** The logged-in user, for pages that are only shown after login. */
export function useUser(): User {
  const { user } = useAuth();
  if (!user) throw new Error("useUser needs a logged-in user");
  return user;
}
