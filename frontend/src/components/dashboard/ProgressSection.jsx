import React from 'react';

export default function ProgressSection() {
  return (
    <section className="section-pad progress-section">
      <div className="progress-head">
        <div className="section-kicker">02 / The build map</div>
        <span>Our work, in sequence</span>
      </div>

      <div className="progress-track">
        <div className="progress-step done">
          <span>01</span>
          <strong>Understand</strong>
          <small>Problem and field need mapped</small>
        </div>
        <div className="progress-step done">
          <span>02</span>
          <strong>Design</strong>
          <small>Dashboard and user journeys shaped</small>
        </div>
        <div className="progress-step active">
          <span>03</span>
          <strong>Connect</strong>
          <small>Frontend, API and MySQL layers</small>
        </div>
        <div className="progress-step">
          <span>04</span>
          <strong>Detect</strong>
          <small>YOLO model and density testing</small>
        </div>
        <div className="progress-step">
          <span>05</span>
          <strong>Pilot</strong>
          <small>Routes, ward teams and feedback</small>
        </div>
      </div>
    </section>
  );
}
