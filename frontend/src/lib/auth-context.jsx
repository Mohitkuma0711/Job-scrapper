import { createContext, useContext, useEffect, useState } from "react";

import { api, clearSession, readSession, writeSession } from "./api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [session, setSession] = useState(readSession());
  const [ready, setReady] = useState(false);

  const persistSession = (nextSession) => {
    if (nextSession) {
      writeSession(nextSession);
    } else {
      clearSession();
    }
    setSession(nextSession);
  };

  const login = (payload) => {
    persistSession({
      token: payload.accessToken,
      user: payload.user,
    });
  };

  const logout = () => {
    persistSession(null);
  };

  const updateUser = (user) => {
    setSession((currentSession) => {
      if (!currentSession) {
        return currentSession;
      }
      const nextSession = { ...currentSession, user };
      writeSession(nextSession);
      return nextSession;
    });
  };

  const refreshUser = async () => {
    const currentSession = readSession();
    if (!currentSession?.token) {
      setReady(true);
      return null;
    }

    try {
      const response = await api.get("/auth/me");
      updateUser(response.data.user);
      return response.data.user;
    } catch {
      persistSession(null);
      return null;
    } finally {
      setReady(true);
    }
  };

  useEffect(() => {
    refreshUser();
  }, []);

  return (
    <AuthContext.Provider
      value={{
        ready,
        token: session?.token || null,
        user: session?.user || null,
        isAuthenticated: Boolean(session?.token),
        login,
        logout,
        updateUser,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used inside AuthProvider.");
  }
  return context;
}
