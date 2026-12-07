import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import Dashboard from "./pages/Dashboard";
import Landing from "./pages/Landing";
import Upload from "./pages/Upload";
import Applications from "./pages/Applications";
import { AuthProvider, useAuth } from "./lib/auth-context";

function FullscreenLoader() {
  return (
    <div className="flex min-h-screen items-center justify-center px-4">
      <div className="glass-panel rounded-3xl px-8 py-10 text-center">
        <div className="mx-auto h-10 w-10 rounded-full spinner-ring" />
        <p className="mt-4 text-sm text-white/[0.55]">Loading your workspace…</p>
      </div>
    </div>
  );
}

function ProtectedRoute({ children }) {
  const { isAuthenticated, ready } = useAuth();

  if (!ready) {
    return <FullscreenLoader />;
  }

  return isAuthenticated ? children : <Navigate to="/" replace />;
}

function LandingRoute({ children }) {
  const { ready } = useAuth();

  if (!ready) {
    return <FullscreenLoader />;
  }

  return children;
}

function FallbackRoute() {
  const { isAuthenticated, ready } = useAuth();

  if (!ready) {
    return <FullscreenLoader />;
  }

  return <Navigate to={isAuthenticated ? "/dashboard" : "/"} replace />;
}

function AppRoutes() {
  return (
    <Routes>
      <Route
        path="/"
        element={
          <LandingRoute>
            <Landing />
          </LandingRoute>
        }
      />
      <Route
        path="/dashboard"
        element={
          <ProtectedRoute>
            <Dashboard />
          </ProtectedRoute>
        }
      />
      <Route
        path="/upload"
        element={
          <ProtectedRoute>
            <Upload />
          </ProtectedRoute>
        }
      />
      <Route
        path="/applications"
        element={
          <ProtectedRoute>
            <Applications />
          </ProtectedRoute>
        }
      />
      <Route path="*" element={<FallbackRoute />} />
    </Routes>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </AuthProvider>
  );
}
