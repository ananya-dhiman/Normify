import { useEffect, useState } from 'react';
import { Navigate, Outlet } from 'react-router-dom';
import Sidebar from './Sidebar';
import { hasProfile } from '../database/localDb';
import './ProtectedLayout.css';

/*
   The gate is "has this device been set up", not "is this user logged in".
   There is no session to check because there is no server-side account: the
   only thing that makes the dashboard meaningful is a profile in IndexedDB.
   Someone who clears their browser data is genuinely back to a blank slate,
   which is the honest consequence of storing nothing server-side.
*/
export default function ProtectedLayout() {
  const [state, setState] = useState('checking');

  useEffect(() => {
    let cancelled = false;
    hasProfile()
      .then((exists) => {
        if (!cancelled) setState(exists ? 'ready' : 'missing');
      })
      .catch(() => {
        if (!cancelled) setState('missing');
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (state === 'checking') {
    return (
      <div className="layout-loading">
        <p>Reading your profile from this device...</p>
      </div>
    );
  }

  if (state === 'missing') {
    return <Navigate to="/register" replace />;
  }

  return (
    <div className="protected-layout">
      <Sidebar />
      <main className="main-content">
        <Outlet />
      </main>
    </div>
  );
}
