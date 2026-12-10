import React from 'react';
import { ChevronRight, Camera, Radio, Check } from 'lucide-react';

export default function HowItWorksSection() {
  return (
    <section className="section-pad intro" id="how-it-works">
      <div className="section-kicker">01 / The idea</div>

      <div className="intro-grid">
        <h2>
          Make the invisible
          <br />
          <em>impossible to ignore.</em>
        </h2>
        <div>
          <p className="large-copy">
            Waste becomes a problem when it sits unseen. Clean Bengaluru brings public reports and on-road signals into one clear picture, so the right people can act sooner.
          </p>
          <a className="text-link" href="#city-pulse">
            Explore the city pulse <ChevronRight size={16} />
          </a>
        </div>
      </div>

      <div className="steps">
        <div className="step">
          <span className="step-number">01</span>
          <Camera />
          <h3>Notice</h3>
          <p>A resident shares a photo, or an onboard camera spots a roadside build-up.</p>
        </div>

        <div className="step">
          <span className="step-number">02</span>
          <Radio />
          <h3>Understand</h3>
          <p>Location, density and repeat signals turn an image into a useful priority.</p>
        </div>

        <div className="step">
          <span className="step-number">03</span>
          <Check />
          <h3>Resolve</h3>
          <p>Ward teams get a clear case, close the loop, and leave evidence of action.</p>
        </div>
      </div>
    </section>
  );
}
