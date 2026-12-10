import React from 'react';

export default function PortalHeader({ mode, onBack, onLogout }) {
  const isAdmin = mode === 'admin';

  return (
    <header className="portal-header">
      <div className="portal-head-inner">
        <button className="back-button" onClick={onBack}>
          ← <span>City dashboard</span>
        </button>

        <a className="brand" href="#top">
          <span className="brand-mark">cb</span>
          <span>
            Clean <span className="brand-accent">Bengaluru</span>
          </span>
        </a>

        <div className="portal-identity">
          <span className="portal-badge">
            {isAdmin ? 'Operations' : 'Resident'}
          </span>
          <span className="identity-name">
            {isAdmin ? 'Ward operations' : 'My reports'}
          </span>
          <span className="identity-avatar">
            {isAdmin ? 'WO' : 'SK'}
          </span>
          <button className="logout-button" onClick={onLogout}>
            Sign out
          </button>
        </div>
      </div>
    </header>
  );
}
