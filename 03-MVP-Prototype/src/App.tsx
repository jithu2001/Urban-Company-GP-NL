import { useEffect } from 'react';
import { Route, Routes, useLocation } from 'react-router-dom';
import { BottomNav } from './components/ui';
import { HomePage } from './pages/Home';
import { ProfessionalsPage } from './pages/Professionals';
import { ProfessionalProfilePage } from './pages/ProfessionalProfile';
import { CategoryPage, ServiceDetailsPage } from './pages/Services';
import { AssistantPage } from './pages/Assistant';
import { ClarifyPage } from './pages/Clarify';
import { RecommendationsPage } from './pages/Recommendations';
import { ProfessionalSelectPage } from './pages/ProfessionalSelect';
import { SlotPage, ReschedulePage } from './pages/Slot';
import { CheckoutPage } from './pages/Checkout';
import { ChecklistPage } from './pages/Checklist';
import { ConfirmationPage } from './pages/Confirmation';
import { BookingsPage } from './pages/Bookings';
import { BookingDetailsPage } from './pages/BookingDetails';
import { SavedPage } from './pages/Saved';
import { ProfilePage } from './pages/Profile';
import { AboutPage } from './pages/About';
import { MetricsPage } from './pages/Metrics';
import { NotificationsPage } from './pages/Notifications';
import { NotFoundPage } from './pages/NotFound';

const TAB_ROOTS = ['/', '/bookings', '/saved', '/profile', '/professionals'];

export function App() {
  const { pathname, hash } = useLocation();
  useEffect(() => {
    const el = hash ? document.getElementById(hash.slice(1)) : null;
    if (el) el.scrollIntoView({ block: 'start' });
    else window.scrollTo(0, 0);
  }, [pathname, hash]);
  const showNav = TAB_ROOTS.includes(pathname);
  return (
    <div className="mx-auto flex min-h-dvh max-w-[480px] flex-col bg-white shadow-[0_0_0_1px_rgba(0,0,0,0.04)]">
      <main className="flex flex-1 flex-col">
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/professionals" element={<ProfessionalsPage />} />
          <Route path="/professionals/:id" element={<ProfessionalProfilePage />} />
          <Route path="/category/:id" element={<CategoryPage />} />
          <Route path="/services/:id" element={<ServiceDetailsPage />} />
          <Route path="/assistant" element={<AssistantPage />} />
          <Route path="/assistant/clarify" element={<ClarifyPage />} />
          <Route path="/assistant/results" element={<RecommendationsPage />} />
          <Route path="/book/:key/professional" element={<ProfessionalSelectPage />} />
          <Route path="/book/:key/slot" element={<SlotPage />} />
          <Route path="/book/:key/checklist" element={<ChecklistPage />} />
          <Route path="/checkout" element={<CheckoutPage />} />
          <Route path="/confirmation" element={<ConfirmationPage />} />
          <Route path="/bookings" element={<BookingsPage />} />
          <Route path="/bookings/:id" element={<BookingDetailsPage />} />
          <Route path="/bookings/:id/reschedule" element={<ReschedulePage />} />
          <Route path="/saved" element={<SavedPage />} />
          <Route path="/profile" element={<ProfilePage />} />
          <Route path="/about" element={<AboutPage />} />
          <Route path="/metrics" element={<MetricsPage />} />
          <Route path="/notifications" element={<NotificationsPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </main>
      {showNav && <BottomNav />}
    </div>
  );
}
