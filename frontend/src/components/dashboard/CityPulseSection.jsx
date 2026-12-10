import React, { useState, useEffect, useCallback } from 'react';
import { ChevronRight, RefreshCw, Filter, AlertTriangle, ShieldCheck, MapPin, X, ArrowUpRight } from 'lucide-react';
import { reportService } from '../../services/api';
import CityHotspotMap from '../map/CityHotspotMap';

export default function CityPulseSection() {
  const [hotspots, setHotspots] = useState([]);
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [selectedHotspot, setSelectedHotspot] = useState(null);
  const [resetViewTrigger, setResetViewTrigger] = useState(0);

  // Filters
  const [severityFilter, setSeverityFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');

  const fetchHotspots = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = {};
      if (severityFilter !== 'all') params.min_severity = severityFilter;
      if (statusFilter !== 'all') params.status = statusFilter;

      const data = await reportService.getHotspots(params);
      const items = data.items || [];
      setHotspots(items);
      setSummary(data.summary || null);

      // If currently selected hotspot is no longer in filtered list, reset selection
      if (selectedHotspot && !items.some(h => h.id === selectedHotspot.id)) {
        setSelectedHotspot(null);
      }
    } catch (err) {
      setError(err.message || 'Unable to load real-time city hotspots.');
    } finally {
      setLoading(false);
    }
  }, [severityFilter, statusFilter, selectedHotspot]);

  useEffect(() => {
    fetchHotspots();
  }, [severityFilter, statusFilter]);

  const handleRowClick = (spot) => {
    setSelectedHotspot(spot);
  };

  const handleResetView = () => {
    setSelectedHotspot(null);
    setResetViewTrigger(prev => prev + 1);
  };

  const severityBadgeClass = (sev) => {
    const s = (sev || 'low').toLowerCase();
    if (s === 'critical') return 'badge-critical';
    if (s === 'high') return 'badge-high';
    if (s === 'moderate') return 'badge-moderate';
    return 'badge-low';
  };

  return (
    <section className="pulse-section" id="city-pulse">
      <div className="section-pad pulse-inner">
        {/* Header */}
        <div className="pulse-head">
          <div>
            <div className="section-kicker light">02 / City pulse</div>
            <h2>
              Where attention
              <br />
              <em>is needed now.</em>
            </h2>
          </div>
          <div className="pulse-meta">
            <span className="live-dot" /> Live Geospatial Engine
            <br />
            <small>Connected to BBMP road sensors & citizen signals.</small>
          </div>
        </div>

        {/* Citywide Summary KPI Cards */}
        <div style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
          gap: '14px',
          marginBottom: '24px'
        }}>
          <div style={{ background: '#1c352a', padding: '16px 20px', borderRadius: '4px', border: '1px solid #284c3c' }}>
            <div style={{ font: '11px "DM Mono", monospace', textTransform: 'uppercase', color: '#91a497', letterSpacing: '0.06em' }}>
              Active Hotspots
            </div>
            <div style={{ font: '600 28px "DM Mono", monospace', color: '#eff0e8', marginTop: '4px' }}>
              {summary ? String(summary.active_hotspots).padStart(2, '0') : String(hotspots.length).padStart(2, '0')}
            </div>
          </div>

          <div style={{ background: '#1c352a', padding: '16px 20px', borderRadius: '4px', border: '1px solid #284c3c' }}>
            <div style={{ font: '11px "DM Mono", monospace', textTransform: 'uppercase', color: '#f87171', letterSpacing: '0.06em' }}>
              Critical Zones
            </div>
            <div style={{ font: '600 28px "DM Mono", monospace', color: '#f87171', marginTop: '4px' }}>
              {summary ? String(summary.critical_hotspots).padStart(2, '0') : '00'}
            </div>
          </div>

          <div style={{ background: '#1c352a', padding: '16px 20px', borderRadius: '4px', border: '1px solid #284c3c' }}>
            <div style={{ font: '11px "DM Mono", monospace', textTransform: 'uppercase', color: '#fb923c', letterSpacing: '0.06em' }}>
              High Priority
            </div>
            <div style={{ font: '600 28px "DM Mono", monospace', color: '#fb923c', marginTop: '4px' }}>
              {summary ? String(summary.high_hotspots).padStart(2, '0') : '00'}
            </div>
          </div>

          <div style={{ background: '#1c352a', padding: '16px 20px', borderRadius: '4px', border: '1px solid #284c3c' }}>
            <div style={{ font: '11px "DM Mono", monospace', textTransform: 'uppercase', color: '#91a497', letterSpacing: '0.06em' }}>
              Geotagged Reports
            </div>
            <div style={{ font: '600 28px "DM Mono", monospace', color: '#eff0e8', marginTop: '4px' }}>
              {summary ? String(summary.total_geolocated_reports).padStart(2, '0') : '00'}
            </div>
          </div>
        </div>

        {/* Filter Controls Bar */}
        <div style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          flexWrap: 'wrap',
          gap: '12px',
          padding: '12px 18px',
          background: '#162e24',
          borderRadius: '4px',
          border: '1px solid #284c3c',
          marginBottom: '20px'
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
            <span style={{ font: '11px "DM Mono", monospace', color: '#91a497', textTransform: 'uppercase', display: 'flex', alignItems: 'center', gap: '5px' }}>
              <Filter size={13} /> Severity:
            </span>
            {['all', 'critical', 'high', 'moderate', 'low'].map((sev) => (
              <button
                key={sev}
                type="button"
                onClick={() => setSeverityFilter(sev)}
                style={{
                  background: severityFilter === sev ? '#d0df76' : 'transparent',
                  color: severityFilter === sev ? '#162e24' : '#eff0e8',
                  border: severityFilter === sev ? '1px solid #d0df76' : '1px solid #3f6250',
                  padding: '4px 10px',
                  borderRadius: '3px',
                  fontSize: '11px',
                  fontFamily: '"DM Mono", monospace',
                  textTransform: 'uppercase',
                  fontWeight: severityFilter === sev ? '700' : '500',
                  cursor: 'pointer'
                }}
              >
                {sev}
              </button>
            ))}
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
            <span style={{ font: '11px "DM Mono", monospace', color: '#91a497', textTransform: 'uppercase' }}>
              Status:
            </span>
            {['all', 'open', 'resolved'].map((stat) => (
              <button
                key={stat}
                type="button"
                onClick={() => setStatusFilter(stat)}
                style={{
                  background: statusFilter === stat ? '#d0df76' : 'transparent',
                  color: statusFilter === stat ? '#162e24' : '#eff0e8',
                  border: statusFilter === stat ? '1px solid #d0df76' : '1px solid #3f6250',
                  padding: '4px 10px',
                  borderRadius: '3px',
                  fontSize: '11px',
                  fontFamily: '"DM Mono", monospace',
                  textTransform: 'uppercase',
                  fontWeight: statusFilter === stat ? '700' : '500',
                  cursor: 'pointer'
                }}
              >
                {stat}
              </button>
            ))}

            <button
              type="button"
              onClick={fetchHotspots}
              title="Refresh hotspots"
              style={{
                background: 'transparent',
                border: '1px solid #3f6250',
                color: '#eff0e8',
                padding: '4px 8px',
                borderRadius: '3px',
                display: 'flex',
                alignItems: 'center',
                cursor: 'pointer'
              }}
            >
              <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
            </button>
          </div>
        </div>

        {/* Main Grid: Interactive Map + Hotspot List */}
        <div className="pulse-grid">
          {/* Map Card */}
          <div className="map-card" style={{ position: 'relative', overflow: 'hidden' }}>
            <div className="map-card-top">
              <span>Interactive OpenStreetMap · Bengaluru</span>
              <span className="map-legend">
                <i style={{ background: '#dc2626' }} /> Critical
                <i style={{ background: '#ea580c', marginLeft: '8px' }} /> High
                <i style={{ background: '#d97706', marginLeft: '8px' }} /> Moderate
                <i style={{ background: '#16a34a', marginLeft: '8px' }} /> Low
              </span>
            </div>

            {/* Real Interactive Leaflet Map */}
            <div style={{ height: '480px', width: '100%', position: 'relative' }}>
              <CityHotspotMap
                hotspots={hotspots}
                selectedHotspot={selectedHotspot}
                onSelectHotspot={setSelectedHotspot}
                resetViewTrigger={resetViewTrigger}
              />

              {/* Floating Hotspot Detail Inspection Card */}
              {selectedHotspot && (
                <div style={{
                  position: 'absolute',
                  bottom: '16px',
                  left: '16px',
                  right: '16px',
                  zIndex: 1000,
                  background: 'rgba(21, 46, 36, 0.96)',
                  backdropFilter: 'blur(8px)',
                  border: '1px solid #3f6250',
                  borderRadius: '6px',
                  padding: '16px',
                  color: '#eff0e8',
                  boxShadow: '0 8px 24px rgba(0,0,0,0.4)',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  gap: '14px',
                  flexWrap: 'wrap'
                }}>
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '4px' }}>
                      <span style={{
                        background: selectedHotspot.severity === 'critical' ? '#dc2626' : selectedHotspot.severity === 'high' ? '#ea580c' : selectedHotspot.severity === 'moderate' ? '#d97706' : '#16a34a',
                        color: '#fff',
                        fontSize: '10px',
                        fontWeight: '700',
                        textTransform: 'uppercase',
                        padding: '2px 6px',
                        borderRadius: '3px'
                      }}>
                        {selectedHotspot.severity}
                      </span>
                      <strong style={{ fontSize: '15px', color: '#fff' }}>{selectedHotspot.name}</strong>
                    </div>
                    <div style={{ fontSize: '12px', color: '#a3b8aa' }}>
                      Ward/Area: <strong>{selectedHotspot.area}</strong> · Reports: <strong>{selectedHotspot.report_count}</strong> · Footprint: <strong>~{Math.round(selectedHotspot.radius_meters || 50)}m radius</strong>
                    </div>
                    <div style={{ fontSize: '11px', color: '#8fa196', marginTop: '2px' }}>
                      Centroid: {selectedHotspot.latitude?.toFixed(5)}, {selectedHotspot.longitude?.toFixed(5)}
                    </div>
                  </div>

                  <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
                    <div style={{ textAlign: 'right' }}>
                      <div style={{ font: '700 24px "DM Mono", monospace', color: '#d0df76' }}>
                        {selectedHotspot.max_density ?? selectedHotspot.score}/100
                      </div>
                      <div style={{ fontSize: '10px', color: '#8fa196', textTransform: 'uppercase' }}>
                        Peak Density
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => setSelectedHotspot(null)}
                      style={{
                        background: 'transparent',
                        border: '1px solid #3f6250',
                        color: '#eff0e8',
                        padding: '6px',
                        borderRadius: '4px',
                        cursor: 'pointer'
                      }}
                      title="Close inspection"
                    >
                      <X size={16} />
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Hotspot List Sidebar */}
          <div className="hotspot-list">
            <div className="list-title" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span>Priority Clusters</span>
              <span>{hotspots.length} active</span>
            </div>

            {loading && hotspots.length === 0 ? (
              <div style={{ padding: '32px 0', textAlign: 'center', color: '#8fa196', fontSize: '13px' }}>
                Loading geospatial hotspots...
              </div>
            ) : hotspots.length === 0 ? (
              <div style={{ padding: '32px 0', textAlign: 'center', color: '#8fa196', fontSize: '13px' }}>
                No hotspots match the selected filter.
              </div>
            ) : (
              <div style={{ maxHeight: '420px', overflowY: 'auto' }}>
                {hotspots.map((loc) => {
                  const isSelected = selectedHotspot?.id === loc.id;
                  const sevColor = loc.severity === 'critical' ? '#f87171' : loc.severity === 'high' ? '#fb923c' : loc.severity === 'moderate' ? '#fde047' : '#86efac';

                  return (
                    <div
                      key={loc.id || loc.name}
                      className="hotspot-row"
                      onClick={() => handleRowClick(loc)}
                      style={{
                        cursor: 'pointer',
                        background: isSelected ? 'rgba(208, 223, 118, 0.12)' : 'transparent',
                        borderLeft: isSelected ? '3px solid #d0df76' : '3px solid transparent',
                        paddingLeft: '10px',
                        transition: 'background 0.2s'
                      }}
                    >
                      <div className="hotspot-score" style={{ color: sevColor }}>
                        {loc.max_density ?? loc.score}
                      </div>
                      <div className="hotspot-info">
                        <strong>{loc.name}</strong>
                        <span>
                          {loc.area} · {loc.report_count} {loc.report_count === 1 ? 'report' : 'reports'} · {loc.severity}
                        </span>
                      </div>
                      <ChevronRight size={17} style={{ color: isSelected ? '#d0df76' : undefined }} />
                    </div>
                  );
                })}
              </div>
            )}

            <button
              type="button"
              className="outline-button"
              onClick={handleResetView}
              style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '6px' }}
            >
              Reset Citywide View <ArrowUpRight size={15} />
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
