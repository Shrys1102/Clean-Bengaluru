import React, { useState } from 'react';
import { X, Camera, CircleAlert, ArrowUpRight } from 'lucide-react';
import { reportService } from '../../services/api';
import LocationSelectorField from './LocationSelectorField';

export default function ReportComposerModal({ onClose, onCreated }) {
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');

    const formData = new FormData(e.currentTarget);
    if (!e.currentTarget.elements.photo?.files?.length) {
      formData.delete('photo');
    }

    try {
      const created = await reportService.submitReport(formData);
      onCreated(created);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="report-composer">
      <div className="composer-head">
        <div>
          <div className="card-kicker">New report</div>
          <h2>
            Make a signal
            <br />
            <em>count.</em>
          </h2>
        </div>
        <button className="close-composer" onClick={onClose} aria-label="Close">
          <X size={19} />
        </button>
      </div>

      <p className="composer-copy">
        A photo, a location, and a few words are enough to help a ward team understand what is happening.
      </p>

      <form className="auth-form" onSubmit={handleSubmit}>
        <LocationSelectorField />

        <label>
          Issue type
          <select name="category" required defaultValue="">
            <option value="" disabled>
              Select a category
            </option>
            <option value="roadside_garbage">Roadside garbage</option>
            <option value="illegal_dumping">Illegal dumping</option>
            <option value="overflowing_bin">Overflowing bin</option>
            <option value="construction_waste">Construction waste</option>
          </select>
        </label>

        <label>
          Description <span className="optional-label">optional</span>
          <textarea
            name="description"
            maxLength={1000}
            placeholder="Add anything that would help the team..."
          />
        </label>

        <label>
          Photo evidence
          <input
            className="file-input"
            name="photo"
            type="file"
            accept="image/jpeg,image/png,image/webp"
          />
          <span className="upload-box">
            <Camera size={20} />
            <span>
              Add a photo
              <small>JPG, PNG or WebP · Max 10 MB</small>
            </span>
          </span>
        </label>

        {error && (
          <div className="form-error">
            <CircleAlert size={15} /> {error}
          </div>
        )}

        <div className="composer-actions">
          <button className="outline-button" type="button" onClick={onClose}>
            Cancel
          </button>
          <button className="button-primary" disabled={loading}>
            {loading ? (
              'Sending...'
            ) : (
              <>
                Submit report <ArrowUpRight size={16} />
              </>
            )}
          </button>
        </div>
      </form>
    </div>
  );
}
