import React, { useState, useEffect } from 'react';
import HomePage from './pages/HomePage';
import ResidentPortal from './pages/ResidentPortal';
import AdminPortal from './pages/AdminPortal';
import ResidentLogin from './components/auth/ResidentLogin';
import ResidentRegister from './components/auth/ResidentRegister';
import AdminLogin from './components/auth/AdminLogin';
import { authService } from './services/api';

export default function App() {
  const [view, setView] = useState('common');

  useEffect(() => {
    const adminToken = localStorage.getItem('cb_admin_session');
    const userToken = localStorage.getItem('cb_session');
    const tokenKey = adminToken ? 'cb_admin_session' : userToken ? 'cb_session' : null;

    if (tokenKey) {
      authService
        .getMe(tokenKey)
        .then(({ user }) => {
          setView(user.role === 'admin' ? 'admin' : 'user');
        })
        .catch(() => {
          localStorage.removeItem(tokenKey);
        });
    }
  }, []);

  if (view === 'admin-login') {
    return (
      <AdminLogin
        onBack={() => setView('common')}
        onSuccess={() => setView('admin')}
      />
    );
  }

  if (view === 'user-login') {
    return (
      <ResidentLogin
        onBack={() => setView('common')}
        onSuccess={() => setView('user')}
        onRegister={() => setView('register')}
      />
    );
  }

  if (view === 'register') {
    return (
      <ResidentRegister
        onBack={() => setView('common')}
        onSuccess={() => setView('user')}
        onLogin={() => setView('user-login')}
      />
    );
  }

  if (view === 'admin') {
    return <AdminPortal onBack={() => setView('common')} />;
  }

  if (view === 'user') {
    return <ResidentPortal onBack={() => setView('common')} />;
  }

  return (
    <HomePage
      onOpenUserLogin={() => setView('user-login')}
      onOpenAdminLogin={() => setView('admin-login')}
    />
  );
}
