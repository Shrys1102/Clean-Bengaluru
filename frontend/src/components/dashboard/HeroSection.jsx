import React from 'react';
import { Sparkles, ArrowUpRight, ChevronRight, Radio, LocateFixed } from 'lucide-react';
import { HOTSPOT_LOCATIONS } from '../../services/api';

export default function HeroSection({ onOpenUserLogin }) {
  return (
    <section className="hero section-pad">
      <div className="hero-copy">
        <p className="eyebrow">
          <Sparkles size={15} /> A civic signal for a living city
        </p>
        <h1>
          Cleaner streets
          <br />
          <em>start with noticing.</em>
        </h1>
        <p className="hero-lede">
          A simple way for Bengaluru to spot roadside waste, route action, and make every neighbourhood feel cared for.
        </p>

        <div className="hero-actions">
          <button className="button-primary" onClick={onOpenUserLogin}>
            Open user portal <ArrowUpRight size={17} />
          </button>
          <a className="text-link" href="#how-it-works">
            See how it works <ChevronRight size={16} />
          </a>
        </div>

        <div className="trust-row">
          <div className="avatar-stack">
            <span>SK</span>
            <span>AR</span>
            <span>MN</span>
          </div>
          <span>
            Built with residents, ward teams
            <br />
            and the routes between them.
          </span>
        </div>
      </div>

      <div className="hero-visual" aria-label="City cleanliness overview">
        <div className="visual-note top-note">
          <span className="signal-icon">
            <Radio size={16} />
          </span>
          <span>
            <strong>Route 201R</strong>
            <small>Signal received 2 min ago</small>
          </span>
        </div>

        <div className="city-map">
          <div className="map-grid" />
          <div className="route route-one" />
          <div className="route route-two" />
          <div className="route route-three" />

          {HOTSPOT_LOCATIONS.map((loc, idx) => (
            <div key={loc.name} className={`map-pin pin-${idx}`}>
              <span style={{ background: loc.color }} />{' '}
            </div>
          ))}

          <div className="map-label label-one">Bellandur</div>
          <div className="map-label label-two">Koramangala</div>
          <div className="map-label label-three">Adugodi</div>

          <div className="map-center">
            <LocateFixed size={16} /> Your city, in focus
          </div>
        </div>

        <div className="visual-note bottom-note">
          <span className="score">68</span>
          <span>
            <strong>City signal</strong>
            <small>Moderate pressure today</small>
          </span>
          <span className="trend">↓ 12%</span>
        </div>
      </div>
    </section>
  );
}
