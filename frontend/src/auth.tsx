import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, tokenStore } from "./api";
import type { TokenPair, User, UserRole } from "./types";

interface RegisterPayload {
  email: string;
  password: string;
  first_name: string;
  last_name: string;
  role: "USER" | "ORGANIZER";
}

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<User>;
  register: (payload: RegisterPayload) => Promise<User>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<User | null>;
  hasRole: (...roles: UserRole[]) => boolean;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshUser = async () => {
    if (!tokenStore.access() && !tokenStore.refresh()) {
      setUser(null);
      return null;
    }
    try {
      const profile = await api<User>("/users/me");
      setUser(profile);
      return profile;
    } catch {
      tokenStore.clear();
      setUser(null);
      return null;
    }
  };

  useEffect(() => {
    refreshUser().finally(() => setLoading(false));
  }, []);

  const login = async (email: string, password: string) => {
    const tokens = await api<TokenPair>("/auth/login", {
      method: "POST",
      body: { email, password },
      auth: false,
    });
    tokenStore.set(tokens);
    const profile = await api<User>("/users/me");
    setUser(profile);
    return profile;
  };

  const register = async (payload: RegisterPayload) => {
    await api<User>("/auth/register", { method: "POST", body: payload, auth: false });
    return login(payload.email, payload.password);
  };

  const logout = async () => {
    const refreshToken = tokenStore.refresh();
    try {
      if (refreshToken) {
        await api<void>("/auth/logout", {
          method: "POST",
          body: { refresh_token: refreshToken },
        });
      }
    } finally {
      tokenStore.clear();
      setUser(null);
    }
  };

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      loading,
      login,
      register,
      logout,
      refreshUser,
      hasRole: (...roles) => Boolean(user && roles.includes(user.role)),
    }),
    [user, loading],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}
