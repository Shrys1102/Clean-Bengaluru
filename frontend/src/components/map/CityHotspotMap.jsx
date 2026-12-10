import React, { useEffect, useMemo } from 'react';
import { MapContainer, TileLayer, Marker, Circle, useMap } from 'react-leaflet';
import { createHotspotBadgeIcon } from './mapIcons';

const BENGALURU_CENTER = [12.9716, 77.5946];

function MapController({ selectedCoords, resetViewTrigger }) {
  const map = useMap();

  useEffect(() => {
    if (selectedCoords && selectedCoords[0] && selectedCoords[1]) {
      map.flyTo(selectedCoords, 15, { duration: 1.0 });
    }
  }, [selectedCoords, map]);

  useEffect(() => {
    if (resetViewTrigger) {
      map.flyTo(BENGALURU_CENTER, 12, { duration: 1.0 });
    }
  }, [resetViewTrigger, map]);

  return null;
}

export default function CityHotspotMap({
  hotspots = [],
  selectedHotspot = null,
  onSelectHotspot,
  resetViewTrigger = 0
}) {
  const severityColors = {
    critical: { stroke: '#dc2626', fill: '#f87171' },
    high: { stroke: '#ea580c', fill: '#fb923c' },
    moderate: { stroke: '#d97706', fill: '#fde047' },
    low: { stroke: '#16a34a', fill: '#86efac' }
  };

  const selectedCoords = useMemo(() => {
    if (selectedHotspot && selectedHotspot.latitude && selectedHotspot.longitude) {
      return [selectedHotspot.latitude, selectedHotspot.longitude];
    }
    return null;
  }, [selectedHotspot]);

  return (
    <div className="city-hotspot-map-container" style={{ width: '100%', height: '100%', minHeight: '440px', position: 'relative' }}>
      <MapContainer
        center={BENGALURU_CENTER}
        zoom={12}
        scrollWheelZoom={false}
        style={{ width: '100%', height: '100%', minHeight: '440px' }}
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />

        <MapController selectedCoords={selectedCoords} resetViewTrigger={resetViewTrigger} />

        {hotspots.map((spot) => {
          if (!spot.latitude || !spot.longitude) return null;
          const pos = [spot.latitude, spot.longitude];
          const isSelected = selectedHotspot?.id === spot.id;
          const sevKey = (spot.severity || 'low').toLowerCase();
          const col = severityColors[sevKey] || severityColors.low;
          const radius = spot.radius_meters || 50;

          return (
            <React.Fragment key={spot.id || `${spot.latitude}-${spot.longitude}`}>
              {/* Spatial footprint radius */}
              <Circle
                center={pos}
                radius={radius}
                pathOptions={{
                  color: col.stroke,
                  fillColor: col.fill,
                  fillOpacity: isSelected ? 0.35 : 0.18,
                  weight: isSelected ? 2.5 : 1.5,
                  dashArray: isSelected ? '4 4' : undefined
                }}
              />

              {/* Severity-coded badge pin */}
              <Marker
                position={pos}
                icon={createHotspotBadgeIcon({
                  severity: spot.severity,
                  score: spot.max_density ?? spot.score ?? 0,
                  size: isSelected ? 44 : 36
                })}
                eventHandlers={{
                  click: () => onSelectHotspot && onSelectHotspot(spot)
                }}
              />
            </React.Fragment>
          );
        })}
      </MapContainer>
    </div>
  );
}
