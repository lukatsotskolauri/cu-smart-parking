import { lazy, Suspense } from 'react';
import { Route, Routes } from 'react-router';
import { Navigation } from './components/Navigation';
import { LoadingState } from './components/States';
import { TopBar } from './components/TopBar';
import { AdminPage } from './pages/AdminPage';
import { SimulationPage } from './pages/SimulationPage';
import { BookingsPage } from './pages/BookingsPage';
import { ForecastPage } from './pages/ForecastPage';
import { LoginPage } from './pages/LoginPage';
import { MapPage } from './pages/MapPage';
import { NotFoundPage } from './pages/NotFoundPage';
import { SchedulePage } from './pages/SchedulePage';

/** Loaded on demand, because the QR reader is large. */
const ScanPage = lazy(() => import('./pages/ScanPage').then((m) => ({ default: m.ScanPage })));

export default function App() {
  return (
    <div className="flex h-dvh flex-col">
      <TopBar />
      <div className="flex min-h-0 flex-1 flex-col md:flex-row">
        <Navigation />
        <main className="min-h-0 min-w-0 flex-1 overflow-y-auto">
          <Suspense fallback={<LoadingState />}>
            <Routes>
              <Route path="/" element={<MapPage />} />
              <Route path="/bookings" element={<BookingsPage />} />
              <Route path="/scan" element={<ScanPage />} />
              <Route path="/schedule" element={<SchedulePage />} />
              <Route path="/forecast" element={<ForecastPage />} />
              <Route path="/simulation" element={<SimulationPage />} />
              <Route path="/admin" element={<AdminPage />} />
              <Route path="/login" element={<LoginPage />} />
              <Route path="*" element={<NotFoundPage />} />
            </Routes>
          </Suspense>
        </main>
      </div>
    </div>
  );
}
