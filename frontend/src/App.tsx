import { Navigate, Route, Routes, useLocation } from 'react-router';
import { Navigation } from './components/Navigation';
import { Toaster } from './components/Toaster';
import { TopBar } from './components/TopBar';
import { AdminPage } from './pages/AdminPage';
import { BookingsPage } from './pages/BookingsPage';
import { LoginPage } from './pages/LoginPage';
import { MapPage } from './pages/MapPage';
import { NotFoundPage } from './pages/NotFoundPage';
import { PlatePage } from './pages/PlatePage';
import { ProfilePage } from './pages/ProfilePage';
import { SchedulePage } from './pages/SchedulePage';
import { useSessionStore } from './stores/session';

export default function App() {
  const user = useSessionStore((s) => s.user);
  const { pathname } = useLocation();
  if (!user) {
    return (
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    );
  }
  return (
    <div className="relative h-dvh">
      <TopBar />
      <div className="flex h-full flex-col md:flex-row">
        <Navigation />
        {/* The padding is the height of the top bar: content scrolls under it. */}
        <main
          key={pathname}
          className="relative min-h-0 min-w-0 flex-1 animate-fade scroll-pt-14 overflow-y-auto pt-14"
        >
          <Routes>
            <Route path="/" element={<MapPage />} />
            <Route path="/bookings" element={<BookingsPage />} />
            <Route path="/plate" element={<PlatePage />} />
            <Route path="/schedule" element={<SchedulePage />} />
            <Route path="/profile" element={<ProfilePage />} />
            <Route path="/admin" element={<AdminPage />} />
            <Route
              path="/login"
              element={<Navigate to={user.role === 'admin' ? '/admin' : '/'} replace />}
            />
            <Route path="*" element={<NotFoundPage />} />
          </Routes>
        </main>
      </div>
      <Toaster />
    </div>
  );
}
