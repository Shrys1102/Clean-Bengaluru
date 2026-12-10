import React from 'react';

export default function AuthLayout({ eyebrow, title, description, children, onBack }) {
  return (
    <div className="auth-shell">
      <div className="auth-side">
        <button className="back-button auth-back" onClick={onBack}>
          ← <span>Back to city dashboard</span>
        </button>

        <div className="auth-brand">
          <span className="brand-mark">cb</span>
          <span>
            Clean <span className="brand-accent">Bengaluru</span>
          </span>
        </div>

        <div className="auth-quote">
          <p>“A city stays clean when its people feel seen.”</p>
          <span>— Clean Bengaluru civic pilot</span>
        </div>
      </div>

      <main className="auth-main">
        <div className="auth-card">
          <div className="section-kicker">{eyebrow}</div>
          <h1>{title}</h1>
          <p className="auth-description">{description}</p>
          {children}
        </div>
      </main>
    </div>
  );
}
