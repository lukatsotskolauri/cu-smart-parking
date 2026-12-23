import { Navigate, Route, Routes } from 'react-router';
import { Navigation } from './components/Navigation';
import { TopBar } from './components/TopBar';
import { AdminPage } from './pages/AdminPage';
import { BookingsPage } from './pages/BookingsPage';
import { ForecastPage } from './pages/ForecastPage';
import { LoginPage } from './pages/LoginPage';
import { MapPage } from './pages/MapPage';
import { NotFoundPage } from './pages/NotFoundPage';
import { PlatePage } from './pages/PlatePage';
import { SchedulePage } from './pages/SchedulePage';
import { useSessionStore } from './stores/session';

export default function App() {
  const user = useSessionStore((s) => s.user);
  if (!user) {
    return (
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    );
  }
  return (
    <div className="flex h-dvh flex-col">
      <TopBar />
      <div className="flex min-h-0 flex-1 flex-col md:flex-row">
        <Navigation />
        <main className="min-h-0 min-w-0 flex-1 overflow-y-auto">
          <Routes>
            <Route path="/" element={<MapPage />} />
            <Route path="/bookings" element={<BookingsPage />} />
            <Route path="/plate" element={<PlatePage />} />
            <Route path="/schedule" element={<SchedulePage />} />
            <Route path="/forecast" element={<ForecastPage />} />
            <Route path="/admin" element={<AdminPage />} />
            <Route
              path="/login"
              element={<Navigate to={user.role === 'admin' ? '/admin' : '/'} replace />}
            />
            <Route path="*" element={<NotFoundPage />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}
