import { useState, useCallback } from 'react';

export function useGeolocation(options = {}) {
  const [location, setLocation] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);

  const isSupported = typeof window !== 'undefined' && 'geolocation' in navigator;

  const getLocation = useCallback(() => {
    if (!isSupported) {
      setError('Geolocation is not supported by your browser.');
      return;
    }

    setLoading(true);
    setError(null);

    const geoOptions = {
      enableHighAccuracy: true,
      timeout: 10000,
      maximumAge: 30000,
      ...options
    };

    navigator.geolocation.getCurrentPosition(
      (position) => {
        setLocation({
          latitude: parseFloat(position.coords.latitude.toFixed(6)),
          longitude: parseFloat(position.coords.longitude.toFixed(6)),
          accuracy: Math.round(position.coords.accuracy)
        });
        setLoading(false);
        setError(null);
      },
      (err) => {
        setLoading(false);
        switch (err.code) {
          case err.PERMISSION_DENIED:
            setError('Location permission was denied. You can select your location on the map instead.');
            break;
          case err.POSITION_UNAVAILABLE:
            setError('Location information is unavailable from your device or network.');
            break;
          case err.TIMEOUT:
            setError('Location request timed out. Please try again or use the map picker.');
            break;
          default:
            setError(err.message || 'An error occurred while detecting your location.');
        }
      },
      geoOptions
    );
  }, [isSupported, options]);

  const clearLocation = useCallback(() => {
    setLocation(null);
    setError(null);
    setLoading(false);
  }, []);

  return {
    location,
    error,
    loading,
    isSupported,
    getLocation,
    clearLocation,
    setLocation
  };
}

export default useGeolocation;
