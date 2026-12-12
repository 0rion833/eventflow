// Маршруты приложения. HashRouter — чтобы SPA работала и с file://, и за FastAPI.
import type { ReactNode } from "react";
import { useEffect } from "react";
import { HashRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AuthProvider, useAuth } from "./state/AuthContext";
import { Shell } from "./components/Shell";
import { Spinner } from "./components/ui";
import { LandingPage } from "./pages/LandingPage";
import { ProgramPage } from "./pages/ProgramPage";
import { CalendarPage } from "./pages/CalendarPage";
import { EventPage } from "./pages/EventPage";
import { MySchedulePage } from "./pages/MySchedulePage";
import { AdminPage } from "./pages/AdminPage";
import { CheckInPage } from "./pages/CheckInPage";
import { ShortCheckPage } from "./pages/ShortCheckPage";
import { ProfilePage } from "./pages/ProfilePage";
import { LoginPage } from "./pages/LoginPage";
import { RegisterOrganizerPage, RegisterParticipantPage } from "./pages/RegisterPage";

function ScrollToTop() {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo({ top: 0, left: 0, behavior: "auto" });
  }, [pathname]);
  return null;
}

function Boot({ children }: { children: ReactNode }) {
  const { booted } = useAuth();
  if (!booted) {
    return (
      <div className="container" style={{ paddingTop: 80 }}>
        <Spinner label="Проверяем сессию…" />
      </div>
    );
  }
  return <>{children}</>;
}

function RequireAuth({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const location = useLocation();
  if (!user) {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  }
  return <>{children}</>;
}

function Inside({ children }: { children: ReactNode }) {
  return <Shell>{children}</Shell>;
}

export function App() {
  return (
    <AuthProvider>
      <HashRouter>
        <ScrollToTop />
        <Boot>
          <Routes>
            {/* публичные страницы */}
            <Route
              path="/"
              element={
                <Inside>
                  <LandingPage />
                </Inside>
              }
            />
            <Route
              path="/program"
              element={
                <Inside>
                  <ProgramPage />
                </Inside>
              }
            />
            <Route
              path="/event/:id"
              element={
                <Inside>
                  <EventPage />
                </Inside>
              }
            />
            <Route
              path="/calendar"
              element={
                <Inside>
                  <CalendarPage />
                </Inside>
              }
            />

            {/* личные */}
            <Route
              path="/profile/:code"
              element={
                <Inside>
                  <ProfilePage />
                </Inside>
              }
            />
            <Route
              path="/profile"
              element={
                <RequireAuth>
                  <Inside>
                    <ProfilePage />
                  </Inside>
                </RequireAuth>
              }
            />
            <Route
              path="/schedule"
              element={
                <RequireAuth>
                  <Inside>
                    <MySchedulePage />
                  </Inside>
                </RequireAuth>
              }
            />

            {/* организатор */}
            <Route
              path="/admin"
              element={
                <RequireAuth>
                  <Inside>
                    <AdminPage />
                  </Inside>
                </RequireAuth>
              }
            />
            <Route
              path="/check-in"
              element={
                <RequireAuth>
                  <Inside>
                    <CheckInPage />
                  </Inside>
                </RequireAuth>
              }
            />
            <Route
              path="/c/:code"
              element={
                <RequireAuth>
                  <Inside>
                    <ShortCheckPage />
                  </Inside>
                </RequireAuth>
              }
            />

            {/* авторизация — без общего каркаса */}
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register/participant" element={<RegisterParticipantPage />} />
            <Route path="/register/organizer" element={<RegisterOrganizerPage />} />

            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Boot>
      </HashRouter>
    </AuthProvider>
  );
}
