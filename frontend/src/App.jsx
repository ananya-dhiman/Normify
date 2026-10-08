import { Routes, Route, Navigate } from 'react-router-dom';
import ProtectedLayout from './components/ProtectedLayout';
import LandingPage from './pages/LandingPage';
import RegisterPage from './pages/RegisterPage';
import DashboardPage from './pages/DashboardPage';
import ChecklistPage from './pages/ChecklistPage';
import ProfilePage from './pages/ProfilePage';

/*
   There is no /login route. The server stores no user accounts, so there is
   nothing to authenticate against; /register is device setup, and the
   protected routes are gated on a profile existing in IndexedDB. See
   src/_removed/README.md for what was taken out and why.
*/
export default function App() {
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/register" element={<RegisterPage />} />

      {/* Anyone following an old bookmark lands on setup, not a dead route. */}
      <Route path="/login" element={<Navigate to="/register" replace />} />

      <Route element={<ProtectedLayout />}>
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/checklist" element={<ChecklistPage />} />
        <Route path="/profile" element={<ProfilePage />} />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
