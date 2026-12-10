import React, { useState, useEffect, useMemo, useRef } from 'react';
import { MapContainer, TileLayer, Marker, useMapEvents, useMap } from 'react-leaflet';
import { X, Navigation, Check, MapPin, AlertCircle } from 'lucide-react';
import { createPinIcon } from './mapIcons';
import { useGeolocation } from '../../hooks/useGeolocation';

const DEFAULT_BENGALURU_CENTER = [12.9716, 77.5946]; // Central Bengaluru

function MapEventsHandler({ onLocationChange }) {
  useMapEvents({
    click(e) {
      onLocationChange(e.latlng.lat, e.latlng.lng);
    }
  });
  return null;
}

function MapFlyTo({ center }) {
  const map = useMap();
  useEffect(() => {
    if (center && center[0] && center[1]) {
      map.flyTo(center, 16, { duration: 1.2 });
    }
  }, [center, map]);
  return null;
}

export default function LocationPickerModal({
  isOpen,
  onClose,
  initialCoords = null,
  onConfirm
}) {
  const [position, setPosition] = useState(
    initialCoords && initialCoords.latitude && initialCoords.longitude
      ? [parseFloat(initialCoords.latitude), parseFloat(initialCoords.longitude)]
      : DEFAULT_BENGALURU_CENTER
  );
  const [flyTarget, setFlyTarget] = useState(null);
  const [accuracy, setAccuracy] = useState(initialCoords?.accuracy || null);

  const { location: gpsLocation, error: gpsError, loading: gpsLoading, getLocation } = useGeolocation();

  useEffect(() => {
    if (initialCoords && initialCoords.latitude && initialCoords.longitude) {
      const coords = [parseFloat(initialCoords.latitude), parseFloat(initialCoords.longitude)];
      setPosition(coords);
      setFlyTarget(coords);
    }
  }, [initialCoords]);

  useEffect(() => {
    if (gpsLocation) {
      const coords = [gpsLocation.latitude, gpsLocation.longitude];
      setPosition(coords);
      setFlyTarget(coords);
      setAccuracy(gpsLocation.accuracy);
    }
  }, [gpsLocation]);

  const markerIcon = useMemo(() => {
    return createPinIcon({ color: '#0f766e', size: 40 });
  }, []);

  const markerRef = useRef(null);
  const eventHandlers = useMemo(
    () => ({
      dragend() {
        const marker = markerRef.current;
        if (marker != null) {
          const latlng = marker.getLatLng();
          setPosition([parseFloat(latlng.lat.toFixed(6)), parseFloat(latlng.lng.toFixed(6))]);
        }
      }
    }),
    []
  );

  const handleMapClick = (lat, lng) => {
    setPosition([parseFloat(lat.toFixed(6)), parseFloat(lng.toFixed(6))]);
  };

  const handleConfirm = () => {
    onConfirm({
      latitude: parseFloat(position[0].toFixed(6)),
      longitude: parseFloat(position[1].toFixed(6)),
      accuracy: accuracy || 10,
      source: gpsLocation ? 'gps' : 'map_picker'
    });
    onClose();
  };

  if (!isOpen) return null;

  return (
    <div className="modal-backdrop" onClick={onClose} style={{ zIndex: 1100 }}>
      <div
        className="report-modal"
        onClick={(e) => e.stopPropagation()}
        style={{ maxWidth: '640px', width: '92%', maxHeight: '90vh', display: 'flex', flexDirection: 'column' }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '16px' }}>
          <div>
            <div className="card-kicker">Geospatial accuracy</div>
            <h2 style={{ fontSize: '20px', margin: '4px 0 0 0' }}>
              Confirm incident location
            </h2>
            <p style={{ margin: '4px 0 0 0', fontSize: '13px', color: '#6b7280' }}>
              Click or drag the pin to set the exact incident location on the map.
            </p>
          </div>
          <button className="close-composer" onClick={onClose} aria-label="Close">
            <X size={19} />
          </button>
        </div>

        {gpsError && (
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '8px 12px', background: '#fef2f2', border: '1px solid #fecaca', borderRadius: '6px', fontSize: '12px', color: '#b91c1c', marginBottom: '12px' }}>
            <AlertCircle size={15} />
            <span>{gpsError}</span>
          </div>
        )}

        <div style={{ height: '360px', width: '100%', borderRadius: '8px', overflow: 'hidden', position: 'relative', border: '1px solid #e5e7eb' }}>
          <MapContainer
            center={position}
            zoom={15}
            scrollWheelZoom={true}
            style={{ height: '100%', width: '100%' }}
          >
            <TileLayer
              attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
              url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            />
            <Marker
              draggable={true}
              eventHandlers={eventHandlers}
              position={position}
              ref={markerRef}
              icon={markerIcon}
            />
            <MapEventsHandler onLocationChange={handleMapClick} />
            {flyTarget && <MapFlyTo center={flyTarget} />}
          </MapContainer>

          <button
            type="button"
            onClick={getLocation}
            disabled={gpsLoading}
            style={{
              position: 'absolute',
              top: '12px',
              right: '12px',
              zIndex: 1000,
              display: 'flex',
              alignItems: 'center',
              gap: '6px',
              background: '#ffffff',
              border: '1px solid #d1d5db',
              borderRadius: '6px',
              padding: '6px 12px',
              fontSize: '12px',
              fontWeight: '600',
              color: '#111827',
              boxShadow: '0 2px 4px rgba(0,0,0,0.1)',
              cursor: gpsLoading ? 'wait' : 'pointer'
            }}
          >
            <Navigation size={14} className={gpsLoading ? 'animate-spin' : ''} />
            {gpsLoading ? 'Detecting GPS...' : 'Locate Me'}
          </button>
        </div>

        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '16px', flexWrap: 'wrap', gap: '12px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '13px', color: '#374151' }}>
            <MapPin size={16} color="#0f766e" />
            <span>
              <strong>Lat:</strong> {position[0].toFixed(5)}, <strong>Lng:</strong> {position[1].toFixed(5)}
              {accuracy && <small style={{ color: '#6b7280', marginLeft: '6px' }}>(±{accuracy}m)</small>}
            </span>
          </div>

          <div style={{ display: 'flex', gap: '8px' }}>
            <button
              type="button"
              className="outline-button"
              onClick={onClose}
              style={{ padding: '8px 16px', fontSize: '13px' }}
            >
              Cancel
            </button>
            <button
              type="button"
              className="button-dark"
              onClick={handleConfirm}
              style={{ display: 'flex', alignItems: 'center', gap: '6px', padding: '8px 18px', fontSize: '13px' }}
            >
              <Check size={16} /> Confirm Location
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
