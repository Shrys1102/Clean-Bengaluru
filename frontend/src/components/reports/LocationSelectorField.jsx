import React, { useState, useEffect } from 'react';
import { MapPin, Navigation, Map, X, AlertCircle, CheckCircle2 } from 'lucide-react';
import { useGeolocation } from '../../hooks/useGeolocation';
import LocationPickerModal from '../map/LocationPickerModal';

export default function LocationSelectorField({ defaultValue = '', onLocationChange = null }) {
  const [locationLabel, setLocationLabel] = useState(defaultValue);
  const [coords, setCoords] = useState(null); // { latitude, longitude, accuracy, source }
  const [isMapPickerOpen, setIsMapPickerOpen] = useState(false);

  const {
    location: gpsLocation,
    error: gpsError,
    loading: gpsLoading,
    getLocation,
    clearLocation: clearGps
  } = useGeolocation();

  // Handle GPS location resolution
  useEffect(() => {
    if (gpsLocation) {
      const newCoords = {
        latitude: gpsLocation.latitude,
        longitude: gpsLocation.longitude,
        accuracy: gpsLocation.accuracy,
        source: 'gps'
      };
      setCoords(newCoords);
      if (onLocationChange) onLocationChange(newCoords);
      if (!locationLabel.trim()) {
        setLocationLabel(`GPS Location (${gpsLocation.latitude.toFixed(4)}, ${gpsLocation.longitude.toFixed(4)})`);
      }
    }
  }, [gpsLocation]);

  const handleMapConfirm = (pickedCoords) => {
    setCoords(pickedCoords);
    if (onLocationChange) onLocationChange(pickedCoords);
    if (!locationLabel.trim()) {
      setLocationLabel(`Map Location (${pickedCoords.latitude.toFixed(4)}, ${pickedCoords.longitude.toFixed(4)})`);
    }
  };

  const handleClearCoords = () => {
    setCoords(null);
    clearGps();
    if (onLocationChange) onLocationChange(null);
  };

  return (
    <div className="location-selector-field" style={{ marginBottom: '16px' }}>
      <label style={{ display: 'block', marginBottom: '6px', fontWeight: '500', fontSize: '14px' }}>
        Location
        <input
          name="location"
          type="text"
          required
          placeholder="e.g. 8th Main, Koramangala or landmark"
          value={locationLabel}
          onChange={(e) => setLocationLabel(e.target.value)}
          style={{ width: '100%', marginTop: '4px' }}
        />
      </label>

      {/* Hidden inputs forwarded with standard FormData submission */}
      <input type="hidden" name="latitude" value={coords?.latitude ?? ''} />
      <input type="hidden" name="longitude" value={coords?.longitude ?? ''} />
      <input type="hidden" name="location_accuracy" value={coords?.accuracy ?? ''} />
      <input type="hidden" name="location_source" value={coords?.source ?? ''} />

      {/* Coordinate status readout or action buttons */}
      {coords ? (
        <div style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '8px 12px',
          background: '#f0fdf4',
          border: '1px solid #bbf7d0',
          borderRadius: '6px',
          fontSize: '12px',
          color: '#166534',
          marginTop: '6px'
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
            <CheckCircle2 size={15} color="#16a34a" />
            <span>
              <strong>{coords.source === 'gps' ? 'GPS Tagged' : 'Map Pin Selected'}:</strong> {coords.latitude.toFixed(5)}, {coords.longitude.toFixed(5)}
              {coords.accuracy && <small style={{ color: '#15803d', marginLeft: '4px' }}>(±{coords.accuracy}m)</small>}
            </span>
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <button
              type="button"
              onClick={() => setIsMapPickerOpen(true)}
              style={{
                background: 'none',
                border: 'none',
                color: '#0f766e',
                fontWeight: '600',
                fontSize: '12px',
                cursor: 'pointer',
                padding: '2px 4px'
              }}
            >
              Adjust
            </button>
            <button
              type="button"
              onClick={handleClearCoords}
              style={{
                background: 'none',
                border: 'none',
                color: '#dc2626',
                cursor: 'pointer',
                padding: '2px'
              }}
              title="Remove coordinates"
            >
              <X size={14} />
            </button>
          </div>
        </div>
      ) : (
        <div style={{ display: 'flex', gap: '8px', marginTop: '6px', flexWrap: 'wrap' }}>
          <button
            type="button"
            onClick={getLocation}
            disabled={gpsLoading}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '6px',
              padding: '6px 12px',
              background: '#f9fafb',
              border: '1px solid #d1d5db',
              borderRadius: '6px',
              fontSize: '12px',
              color: '#374151',
              cursor: gpsLoading ? 'wait' : 'pointer'
            }}
          >
            <Navigation size={13} className={gpsLoading ? 'animate-spin' : ''} />
            {gpsLoading ? 'Detecting GPS...' : 'Use current GPS'}
          </button>

          <button
            type="button"
            onClick={() => setIsMapPickerOpen(true)}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '6px',
              padding: '6px 12px',
              background: '#f9fafb',
              border: '1px solid #d1d5db',
              borderRadius: '6px',
              fontSize: '12px',
              color: '#374151',
              cursor: 'pointer'
            }}
          >
            <Map size={13} />
            Pick on map
          </button>
        </div>
      )}

      {gpsError && !coords && (
        <div style={{
          display: 'flex',
          alignItems: 'center',
          gap: '6px',
          marginTop: '6px',
          fontSize: '12px',
          color: '#b91c1c'
        }}>
          <AlertCircle size={13} />
          <span>{gpsError}</span>
        </div>
      )}

      {/* Interactive Leaflet Map Picker Modal */}
      <LocationPickerModal
        isOpen={isMapPickerOpen}
        onClose={() => setIsMapPickerOpen(false)}
        initialCoords={coords}
        onConfirm={handleMapConfirm}
      />
    </div>
  );
}
