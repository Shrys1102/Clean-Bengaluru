import React, { useState } from 'react';
import { X, Check, Camera, MapPin, CircleAlert, ArrowUpRight } from 'lucide-react';
import { reportService } from '../../services/api';
import LocationSelectorField from './LocationSelectorField';

export default function PublicReportModal({ isOpen, onClose }) {
  const [success, setSuccess] = useState(false);
  const [caseId, setCaseId] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  if (!isOpen) return null;

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');

    const formData = new FormData(e.currentTarget);
    if (!e.currentTarget.elements.photo?.files?.length) {
      formData.delete('photo');
    }

    try {
      const data = await reportService.submitPublicReport(formData);
      setCaseId(data.case_id);
      setSuccess(true);
    } catch (err) {
      setError(err.message || 'The report could not be submitted right now.');
    } finally {
      setLoading(false);
    }
  };

  const handleResetAndClose = () => {
    onClose();
    setSuccess(false);
    setError('');
  };

  return (
    <div className="modal-backdrop" onClick={handleResetAndClose}>
      <div className="report-modal" onClick={(e) => e.stopPropagation()}>
        {success ? (
          <div className="success-state">
            <div className="success-icon">
              <Check size={28} />
            </div>
            <div className="section-kicker">Signal received</div>
            <h2>
              Thank you for
              <br />
              <em>noticing.</em>
            </h2>
            <p>
              Your report has been logged. We'll use the location and image to route it to the right ward team.
            </p>
            <div className="case-id">
              CASE ID <strong>{caseId || 'CB-2026-01482'}</strong>
            </div>
            <button className="button-dark" onClick={handleResetAndClose}>
              Back to city view
            </button>
          </div>
        ) : (
          <>
            <button
              className="close-modal"
              onClick={handleResetAndClose}
              aria-label="Close"
            >
              <X size={20} />
            </button>

            <div className="section-kicker">Add a signal</div>
            <h2>
              What did you
              <br />
              <em>notice?</em>
            </h2>
            <p className="modal-copy">
              A photo and a pin are enough to help a ward team understand what is happening.
            </p>

            <form onSubmit={handleSubmit}>
              <LocationSelectorField />

              <label>
                What is happening
                <select name="category" defaultValue="" required>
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
                    Tap to add a photo
                    <small>JPG or PNG · Max 10 MB</small>
                  </span>
                </span>
              </label>

              <div className="location-chip">
                <MapPin size={15} /> Location access available <span>Optional</span>
              </div>

              {error && (
                <div className="form-error">
                  <CircleAlert size={15} /> {error}
                </div>
              )}

              <button
                className="button-primary full-width"
                type="submit"
                disabled={loading}
              >
                {loading ? (
                  'Sending signal...'
                ) : (
                  <>
                    Submit report <ArrowUpRight size={17} />
                  </>
                )}
              </button>
            </form>
          </>
        )}
      </div>
    </div>
  );
}
