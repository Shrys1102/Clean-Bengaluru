import React from 'react';
import { ShieldCheck, ArrowUpRight } from 'lucide-react';

export default function AboutSection({ onOpenUserLogin, onOpenAdminLogin }) {
  return (
    <section className="section-pad about-section" id="about">
      <div className="about-card">
        <div>
          <div className="section-kicker">03 / Built for Bengaluru</div>
          <h2>
            Small signals.
            <br />
            <em>Real change.</em>
          </h2>
        </div>

        <div className="about-right">
          <p>
            Clean Bengaluru is being developed as an open, accountable layer between the people who live here and the teams who keep it moving.
          </p>

          <div className="security-note">
            <ShieldCheck size={20} />
            <span>
              <strong>Privacy by design</strong>
              <small>Faces and number plates are blurred. Evidence is used only for civic response.</small>
            </span>
          </div>

          <div className="about-actions">
            <button className="button-dark" onClick={onOpenUserLogin}>
              User login <ArrowUpRight size={17} />
            </button>
            <button className="text-link" onClick={onOpenAdminLogin}>
              Admin access <ArrowUpRight size={15} />
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
