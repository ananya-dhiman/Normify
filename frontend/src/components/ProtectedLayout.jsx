import Sidebar from './Sidebar';
import { Outlet } from 'react-router-dom';
import './ProtectedLayout.css';

export default function ProtectedLayout() {
  return (
    <div className="protected-layout">
      <Sidebar />
      <main className="main-content">
        <Outlet />
      </main>
    </div>
  );
}
