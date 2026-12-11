import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, extractApiError } from "./api";
import { supabase, supabaseConfigured } from "./supabase";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [supabaseUser, setSupabaseUser] = useState(null);
  const [user, setUser] = useState(null);
  const [ready, setReady] = useState(false);
  const [authError, setAuthError] = useState("");

  const refreshUser = useCallback(async () => {
    const { data } = await supabase?.auth.getSession() || { data: { session: null } };
    if (!data.session) {
      setUser(null);
      return null;
    }

    const response = await api.get("/auth/me");
    setUser(response.data.user);
    setAuthError("");
    return response.data.user;
  }, []);

  useEffect(() => {
    if (!supabase) {
      setReady(true);
      return undefined;
    }

    const { data: listener } = supabase.auth.onAuthStateChange(async (_event, session) => {
      const currentSupabaseUser = session?.user ?? null;
      setSupabaseUser(currentSupabaseUser);
      if (!currentSupabaseUser) {
        setUser(null);
        setReady(true);
        return;
      }

      try {
        await refreshUser();
      } catch (error) {
        setUser(null);
        setAuthError(extractApiError(error));
      } finally {
        setReady(true);
      }
    });
    return () => listener.subscription.unsubscribe();
  }, [refreshUser]);

  const signUp = async ({ name, email, password }) => {
    if (!supabase) {
      throw new Error("Supabase Authentication is not configured for this app.");
    }
    const { data, error } = await supabase.auth.signUp({
      email: email.trim(),
      password,
      options: { data: { name: name.trim() } },
    });
    if (error) throw error;
    if (!data.session) {
      throw new Error("Check your email to confirm your account, then sign in.");
    }
    return refreshUser();
  };

  const signIn = async ({ email, password }) => {
    if (!supabase) {
      throw new Error("Supabase Authentication is not configured for this app.");
    }
    const { error } = await supabase.auth.signInWithPassword({ email: email.trim(), password });
    if (error) throw error;
    return refreshUser();
  };

  const logout = async () => {
    if (supabase) {
      await supabase.auth.signOut();
    }
    setSupabaseUser(null);
    setUser(null);
    setAuthError("");
  };

  const updateUser = (nextUser) => {
    setUser((currentUser) => (currentUser ? { ...currentUser, ...nextUser } : currentUser));
  };

  return (
    <AuthContext.Provider
      value={{
        ready,
        user,
        authError,
        isAuthenticated: Boolean(supabaseUser && user),
        supabaseConfigured,
        signUp,
        signIn,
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
