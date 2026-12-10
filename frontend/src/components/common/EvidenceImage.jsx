import React, { useState, useEffect } from 'react';
import { API_BASE_URL } from '../../services/api';

/**
 * EvidenceImage handles displaying original or annotated evidence images.
 * If the image URL points to the protected backend API (/api/v1/reports/.../evidence),
 * it fetches the image with the appropriate Bearer token and creates a local Blob URL.
 */
export default function EvidenceImage({ src, className }) {
  const [blobUrl, setBlobUrl] = useState('');

  useEffect(() => {
    let isActive = true;
    if (!src) return;

    if (!src.startsWith(API_BASE_URL)) {
      setBlobUrl(src);
      return;
    }

    const token =
      localStorage.getItem('cb_admin_session') ||
      localStorage.getItem('cb_session');

    fetch(src, {
      headers: token ? { Authorization: `Bearer ${token}` } : {}
    })
      .then((res) => (res.ok ? res.blob() : null))
      .then((blob) => {
        if (isActive && blob) {
          setBlobUrl(URL.createObjectURL(blob));
        }
      })
      .catch(() => {});

    return () => {
      isActive = false;
      if (blobUrl && blobUrl.startsWith('blob:')) {
        URL.revokeObjectURL(blobUrl);
      }
    };
  }, [src]);

  return (
    <div
      className={className}
      style={blobUrl ? { backgroundImage: `url(${blobUrl})` } : undefined}
    />
  );
}
