import React from 'react';

export default function ShowcaseSection() {
  return (
    <section className="section-pad showcase-section">
      <div className="showcase-heading">
        <div>
          <div className="section-kicker">01 / Project progress</div>
          <h2>
            From a signal
            <br />
            <em>to a city response.</em>
          </h2>
        </div>
        <p>
          Everything you see here is part of the system we are building: a shared view of the city, a reliable signal, and a clearer path to action.
        </p>
      </div>

      <div className="feature-board">
        <div className="feature-card feature-card-main">
          <span className="feature-index">01</span>
          <span className="readiness ready">Working now</span>
          <div className="feature-icon">◌</div>
          <h3>Public cleanliness dashboard</h3>
          <p>
            A calm, city-wide view of hotspots, routes, and the signals coming in from residents and cameras.
          </p>
          <div className="feature-meter">
            <span style={{ width: '78%' }} />
          </div>
          <small>78% of the showcase layer complete</small>
        </div>

        <div className="feature-card">
          <span className="feature-index">02</span>
          <span className="readiness ready">Working now</span>
          <div className="feature-icon">⌁</div>
          <h3>AI density scoring</h3>
          <p>
            Detected waste is translated into a 0–100 score so teams can compare urgency across locations.
          </p>
          <div className="score-line">
            <strong>0—100</strong>
            <span>severity scale</span>
          </div>
        </div>

        <div className="feature-card">
          <span className="feature-index">03</span>
          <span className="readiness building">In build</span>
          <div className="feature-icon">⌖</div>
          <h3>Bus route signals</h3>
          <p>
            Side-facing cameras can turn moving journeys into a continuous view of roadside conditions.
          </p>
          <div className="route-count">
            <strong>12</strong>
            <span>pilot routes mapped</span>
          </div>
        </div>

        <div className="feature-card">
          <span className="feature-index">04</span>
          <span className="readiness planned">Next phase</span>
          <div className="feature-icon">↗</div>
          <h3>Ward response loop</h3>
          <p>
            Assignment, before-and-after evidence, and resolution tracking keep the response accountable.
          </p>
          <div className="response-line">
            <span>Submitted</span>
            <i /> <span>Assigned</span>
            <i /> <span>Resolved</span>
          </div>
        </div>
      </div>
    </section>
  );
}
