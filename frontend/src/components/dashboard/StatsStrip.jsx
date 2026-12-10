import React, { useState, useEffect } from 'react';
import { API_BASE_URL } from '../../services/api';

export default function StatsStrip() {
  const [stats, setStats] = useState(null);

  useEffect(() => {
    fetch(`${API_BASE_URL}/api/v1/stats`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (data) setStats(data);
      })
      .catch(() => {});
  }, []);

  return (
    <section className="stats-strip">
      <div>
        <strong>{stats ? stats.total_reports : '—'}</strong>
        <span>persisted reports</span>
      </div>
      <div>
        <strong>{stats ? `${stats.resolved_percentage}%` : '—'}</strong>
        <span>resolved rate</span>
      </div>
      <div>
        <strong>{stats ? stats.registered_cameras : '—'}</strong>
        <span>registered cameras</span>
      </div>
      <div>
        <strong>{stats ? stats.bus_camera_reports : '—'}</strong>
        <span>bus-camera signals</span>
      </div>
    </section>
  );
}
