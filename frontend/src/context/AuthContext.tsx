import React, { createContext, useContext, useEffect, useState } from "react";
import { apiRequest, TokenResponse, UserProfile } from "../lib/api";

interface AuthContextValue {
  user: UserProfile | null;
  accessToken: string | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  bootstrapAdmin: (email: string, fullName: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [accessToken, setAccessToken] = useState<string | null>(() =>
    sessionStorage.getItem("cf_access_token")
  );
  const [refreshToken, setRefreshToken] = useState<string | null>(() =>
    sessionStorage.getItem("cf_refresh_token")
  );
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState<boolean>(Boolean(accessToken));

  useEffect(() => {
    if (!accessToken) {
      setUser(null);
      setLoading(false);
      return;
    }
    setLoading(true);
    apiRequest<UserProfile>("/auth/me", {}, accessToken)
      .then(setUser)
      .catch(() => {
        sessionStorage.removeItem("cf_access_token");
        sessionStorage.removeItem("cf_refresh_token");
        setAccessToken(null);
        setRefreshToken(null);
        setUser(null);
      })
      .finally(() => setLoading(false));
  }, [accessToken]);

  async function login(email: string, password: string) {
    const tokens = await apiRequest<TokenResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password })
    });
    sessionStorage.setItem("cf_access_token", tokens.access_token);
    sessionStorage.setItem("cf_refresh_token", tokens.refresh_token);
    setAccessToken(tokens.access_token);
    setRefreshToken(tokens.refresh_token);
  }

  async function bootstrapAdmin(email: string, fullName: string, password: string) {
    await apiRequest<UserProfile>("/auth/bootstrap", {
      method: "POST",
      body: JSON.stringify({ email, full_name: fullName, password })
    });
    await login(email, password);
  }

  async function logout() {
    if (accessToken && refreshToken) {
      await apiRequest(
        "/auth/logout",
        {
          method: "POST",
          body: JSON.stringify({ refresh_token: refreshToken })
        },
        accessToken
      ).catch(() => undefined);
    }
    sessionStorage.removeItem("cf_access_token");
    sessionStorage.removeItem("cf_refresh_token");
    setAccessToken(null);
    setRefreshToken(null);
    setUser(null);
  }

  return (
    <AuthContext.Provider
      value={{ user, accessToken, loading, login, bootstrapAdmin, logout }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
