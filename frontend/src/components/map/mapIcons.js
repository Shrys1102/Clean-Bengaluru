import L from 'leaflet';

/**
 * Creates a custom SVG DivIcon for Leaflet maps to avoid broken asset bundling.
 */
export function createPinIcon({ color = '#15803d', label = '', size = 36 } = {}) {
  const html = `
    <div style="
      position: relative;
      width: ${size}px;
      height: ${size}px;
      display: flex;
      align-items: center;
      justify-content: center;
      transform: translate(-50%, -100%);
      filter: drop-shadow(0 4px 6px rgba(0,0,0,0.3));
      cursor: pointer;
    ">
      <svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
        <path d="M12 2C8.13 2 5 5.13 5 9C5 14.25 12 22 12 22C12 22 19 14.25 19 9C19 5.13 15.87 2 12 2Z" fill="${color}" stroke="#ffffff" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
        <circle cx="12" cy="9" r="3" fill="#ffffff"/>
      </svg>
      ${label ? `<span style="
        position: absolute;
        top: 4px;
        color: ${color};
        font-weight: 700;
        font-size: 10px;
        font-family: sans-serif;
      ">${label}</span>` : ''}
    </div>
  `;

  return L.divIcon({
    className: 'custom-leaflet-marker',
    html: html,
    iconSize: [size, size],
    iconAnchor: [size / 2, size]
  });
}

/**
 * Creates a circular hotspot badge marker with severity color and pulsing ring.
 */
export function createHotspotBadgeIcon({ severity = 'low', score = 0, size = 38 } = {}) {
  const colors = {
    critical: { bg: '#dc2626', ring: 'rgba(220, 38, 38, 0.4)', text: '#ffffff' },
    high: { bg: '#ea580c', ring: 'rgba(234, 88, 12, 0.35)', text: '#ffffff' },
    moderate: { bg: '#d97706', ring: 'rgba(217, 119, 6, 0.3)', text: '#ffffff' },
    low: { bg: '#16a34a', ring: 'rgba(22, 163, 74, 0.25)', text: '#ffffff' }
  };

  const c = colors[severity.toLowerCase()] || colors.low;
  const isHighOrCritical = severity.toLowerCase() === 'critical' || severity.toLowerCase() === 'high';

  const html = `
    <div style="
      position: relative;
      width: ${size}px;
      height: ${size}px;
      display: flex;
      align-items: center;
      justify-content: center;
      transform: translate(-50%, -50%);
      cursor: pointer;
    ">
      ${isHighOrCritical ? `
        <div style="
          position: absolute;
          inset: -6px;
          border-radius: 50%;
          background: ${c.ring};
          animation: map-pulse 2s cubic-bezier(0.4, 0, 0.6, 1) infinite;
        "></div>
      ` : ''}
      <div style="
        width: ${size}px;
        height: ${size}px;
        border-radius: 50%;
        background: ${c.bg};
        border: 2px solid #ffffff;
        box-shadow: 0 4px 10px rgba(0, 0, 0, 0.25);
        display: flex;
        align-items: center;
        justify-content: center;
        color: ${c.text};
        font-weight: 700;
        font-size: 12px;
        font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
      ">
        ${score}
      </div>
    </div>
  `;

  return L.divIcon({
    className: 'custom-hotspot-marker',
    html: html,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2]
  });
}
