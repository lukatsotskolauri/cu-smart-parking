import { Route, Routes } from 'react-router';
import { Navigation } from './components/Navigation';
import { TopBar } from './components/TopBar';
import { AdminPage } from './pages/AdminPage';
import { AlgorithmsPage } from './pages/AlgorithmsPage';
import { BookingsPage } from './pages/BookingsPage';
import { ForecastPage } from './pages/ForecastPage';
import { LoginPage } from './pages/LoginPage';
import { MapPage } from './pages/MapPage';
import { NotFoundPage } from './pages/NotFoundPage';

export default function App() {
  return (
    <div className="flex h-dvh flex-col">
      <TopBar />
      <div className="flex min-h-0 flex-1 flex-col md:flex-row">
        <Navigation />
        <main className="min-h-0 min-w-0 flex-1 overflow-y-auto">
          <Routes>
            <Route path="/" element={<MapPage />} />
            <Route path="/bookings" element={<BookingsPage />} />
            <Route path="/forecast" element={<ForecastPage />} />
            <Route path="/algorithms" element={<AlgorithmsPage />} />
            <Route path="/admin" element={<AdminPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="*" element={<NotFoundPage />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}
