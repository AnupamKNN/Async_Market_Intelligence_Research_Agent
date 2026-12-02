
import {
  BrowserRouter,
  Navigate,
  Route,
  Routes,
} from "react-router-dom";

import { AuthProvider } from "./context/AuthProvider";
import { useAuth } from "./context/useAuth";
import { lazy, Suspense, type ReactNode } from "react";
import ProfilePage from "./pages/ProfilePage";
import SettingsPage from "./pages/SettingsPage";

const LandingPage = lazy(() => import("./pages/LandingPage"));
const LoginPage = lazy(() => import("./pages/LoginPage"));
const WorkspacePage = lazy(() => import("./pages/WorkspacePage"));
const DatasetsPage = lazy(() => import("./pages/DatasetsPage"));
const DashboardsPage = lazy(() => import("./pages/DashboardsPage"));

function ProtectedRoute({ children }: { children: ReactNode }) {
  const { user, loading, authError } = useAuth();

  if (loading) {
    return (
      <div className="container py-5">
        Restoring your session...
      </div>
    );
  }

  if (authError) {
    return (
      <div className="container py-5" role="alert">
        Unable to verify your session: {authError}
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  return children;
}

function GuestRoute({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div className="container py-5">
        Loading...
      </div>
    );
  }

  if (user) {
    return <Navigate to="/workspace" replace />;
  }

  return children;
}

function AuthenticatedNotFound() {
  const { user, loading } = useAuth();

  if (loading) {
    return <div className="app-loading" role="status">Restoring your session...</div>;
  }

  // Never send an authenticated user to the public landing page because of
  // an unrecognised path. Return them to their authenticated workspace instead.
  return <Navigate to={user ? "/workspace" : "/"} replace />;
}

function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Suspense
          fallback={
            <div className="app-loading" role="status">
              Loading MarketLens AI...
            </div>
          }
        >
          <Routes>
            <Route path="/" element={<LandingPage />} />

            <Route
              path="/login"
              element={
                <GuestRoute>
                  <LoginPage />
                </GuestRoute>
              }
            />

            <Route
              path="/signup"
              element={
                <GuestRoute>
                  <LoginPage />
                </GuestRoute>
              }
            />
            <Route
              path="/datasets"
              element={
                <ProtectedRoute>
                  <DatasetsPage />
                </ProtectedRoute>
              }
            />

            <Route
              path="/workspace"
              element={
                <ProtectedRoute>
                  <WorkspacePage />
                </ProtectedRoute>
              }
            />

            <Route
              path="/dashboards"
              element={
                <ProtectedRoute>
                  <DashboardsPage />
                </ProtectedRoute>
              }
            />

            <Route
              path="/dashboards/:dashboardId"
              element={
                <ProtectedRoute>
                  <DashboardsPage />
                </ProtectedRoute>
              }
            />

            {/* Account pages are eager imports and accept trailing/nested paths so
                direct browser navigation and sidebar navigation resolve identically. */}
            <Route
              path="/profile/*"
              element={
                <ProtectedRoute>
                  <ProfilePage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/settings/*"
              element={
                <ProtectedRoute>
                  <SettingsPage />
                </ProtectedRoute>
              }
            />

            <Route
              path="*"
              element={<AuthenticatedNotFound />}
            />
          </Routes>
        </Suspense>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
