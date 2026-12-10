import React, { useState } from 'react';
import { Menu } from 'lucide-react';

export default function Navbar({ onOpenUserLogin }) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  return (
    <>
      <div className="notice">
        <span className="notice-dot" /> Live pilot across 12 routes{' '}
        <span className="notice-divider" />{' '}
        <span className="notice-muted">Bengaluru, Karnataka</span>
      </div>

      <header className="nav-wrap">
        <a className="brand" href="#top">
          <span className="brand-mark">cb</span>
          <span>
            Clean <span className="brand-accent">Bengaluru</span>
          </span>
        </a>

        <button
          className="mobile-menu"
          onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
          aria-label="Toggle navigation"
        >
          <Menu size={22} />
        </button>

        <nav className={mobileMenuOpen ? 'nav-links open' : 'nav-links'}>
          <a href="#how-it-works">How it works</a>
          <a href="#city-pulse">City pulse</a>
          <a href="#about">About the pilot</a>
          <button className="portal-switch" onClick={onOpenUserLogin}>
            User login
          </button>
        </nav>
      </header>
    </>
  );
}
