import React, { useState, useEffect } from 'react';
import { Check, ArrowUpRight, ChevronRight, ShieldCheck } from 'lucide-react';
import PortalHeader from '../components/layout/PortalHeader';
import ReportComposerModal from '../components/reports/ReportComposerModal';
import EvidenceImage from '../components/common/EvidenceImage';
import { API_BASE_URL, authService, reportService } from '../services/api';

export default function ResidentPortal({ onBack }) {
  const [isComposerOpen, setIsComposerOpen] = useState(false);
  const [successBanner, setSuccessBanner] = useState('');
  const [reports, setReports] = useState([]);
  const [selectedReport, setSelectedReport] = useState(null);
  const [events, setEvents] = useState([]);

  const handleLogout = () => {
    authService
      .logout('cb_session')
      .catch(() => {})
      .finally(() => {
        localStorage.removeItem('cb_session');
        onBack();
      });
  };

  const fetchReports = () => {
    reportService
      .getMyReports()
      .then((res) => setReports(res.items || []))
      .catch(() => {});
  };

  useEffect(() => {
    fetchReports();
  }, []);

  useEffect(() => {
    if (selectedReport?.case_id) {
      reportService
        .getReportDetails(selectedReport.case_id, 'cb_session')
        .then((res) => setEvents(res.events || []))
        .catch(() => setEvents([]));
    } else {
      setEvents([]);
    }
  }, [selectedReport?.case_id]);

  const openCount = reports.filter((r) => r.status !== 'resolved').length;
  const resolvedCount = reports.filter((r) => r.status === 'resolved').length;

  return (
    <div className="portal-shell user-portal">
      <PortalHeader mode="user" onBack={onBack} onLogout={handleLogout} />

      <main className="portal-content">
        {successBanner && (
          <div className="success-banner">
            <Check size={16} /> {successBanner}
          </div>
        )}

        {isComposerOpen ? (
          <ReportComposerModal
            onClose={() => setIsComposerOpen(false)}
            onCreated={(rep) => {
              setIsComposerOpen(false);
              setSuccessBanner(`Report ${rep.case_id} received`);
              fetchReports();
            }}
          />
        ) : (
          <>
            <div className="portal-intro">
              <div>
                <div className="section-kicker">Resident portal</div>
                <h1>
                  Your city,
                  <br />
                  <em>in your hands.</em>
                </h1>
                <p>
                  Report what you notice, follow what happens next, and help your neighbourhood stay visible.
                </p>
              </div>
              <button
                className="button-primary"
                onClick={() => setIsComposerOpen(true)}
              >
                Report an issue <ArrowUpRight size={17} />
              </button>
            </div>

            <div className="user-stat-row">
              <div>
                <span>Open reports</span>
                <strong>{openCount.toString().padStart(2, '0')}</strong>
              </div>
              <div>
                <span>Resolved this year</span>
                <strong>{resolvedCount.toString().padStart(2, '0')}</strong>
              </div>
              <div>
                <span>Neighbourhood</span>
                <strong>Koramangala</strong>
              </div>
            </div>

            <section className="user-grid">
              <div className="portal-card report-start">
                <div className="card-kicker">Quick report</div>
                <h2>
                  See something
                  <br />
                  <em>that needs care?</em>
                </h2>
                <p>
                  A photo and a location can start the process. Your details stay private and are only shared with the ward team handling the case.
                </p>
                <button
                  className="button-dark"
                  onClick={() => setIsComposerOpen(true)}
                >
                  Start a report <ArrowUpRight size={16} />
                </button>
              </div>

              <div className="portal-card my-reports">
                <div className="card-title-row">
                  <div>
                    <div className="card-kicker">Your activity</div>
                    <h2>Recent reports</h2>
                  </div>
                  <span className="quiet-count">
                    {reports.length.toString().padStart(2, '0')} total
                  </span>
                </div>

                {reports.length > 0 ? (
                  reports.slice(0, 4).map((r) => (
                    <button
                      key={r.case_id}
                      className="user-report-row"
                      onClick={() => setSelectedReport(r)}
                    >
                      <div
                        className={`status-dot ${String(r.status).replace('_', '-')}`}
                      />
                      <div>
                        <strong>{r.category}</strong>
                        <span>
                          {r.location_label} · {String(r.status).replace('_', ' ')}
                        </span>
                      </div>
                      <ChevronRight size={16} />
                    </button>
                  ))
                ) : (
                  <div className="empty-state">
                    Your submitted reports will appear here.
                  </div>
                )}
              </div>
            </section>

            {selectedReport && (
              <section className="report-detail-card">
                <div className="card-title-row">
                  <div>
                    <div className="card-kicker">Report detail</div>
                    <h2>{selectedReport.case_id}</h2>
                  </div>
                  <button
                    className="close-detail"
                    onClick={() => setSelectedReport(null)}
                  >
                    Close
                  </button>
                </div>

                <div className="report-detail-meta">
                  <span>{selectedReport.category}</span>
                  <span>{selectedReport.location_label}</span>
                  {selectedReport.latitude && selectedReport.longitude && (
                    <span className="status-pill" style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
                      📍 {Number(selectedReport.latitude).toFixed(4)}, {Number(selectedReport.longitude).toFixed(4)}
                    </span>
                  )}
                  <span
                    className={`status-pill ${String(selectedReport.status).replace('_', '-')}`}
                  >
                    {String(selectedReport.status).replace('_', ' ')}
                  </span>
                  {selectedReport.density_score !== null &&
                    selectedReport.density_score !== undefined && (
                      <span
                        className={`status-pill ${(selectedReport.severity || 'low').toLowerCase()}`}
                      >
                        AI: {selectedReport.density_score}/100
                      </span>
                    )}
                  {selectedReport.ai_visible_area_pct !== null &&
                    selectedReport.ai_visible_area_pct !== undefined && (
                      <span className="status-pill">
                        Area: {selectedReport.ai_visible_area_pct}%
                      </span>
                    )}
                  {selectedReport.ai_estimation_mode && (
                    <span className="mode-badge">
                      {selectedReport.ai_estimation_mode === 'instance_segmentation'
                        ? 'Segmentation'
                        : 'Bounding-Box Union'}
                    </span>
                  )}
                </div>

                {selectedReport.evidence_url && (
                  <EvidenceImage
                    className="resident-evidence"
                    src={
                      selectedReport.annotated_evidence_url
                        ? `${API_BASE_URL}${selectedReport.annotated_evidence_url}`
                        : `${API_BASE_URL}${selectedReport.evidence_url}`
                    }
                  />
                )}

                <div className="resident-timeline">
                  {events.length > 0 ? (
                    events.map((ev, idx) => (
                      <div
                        key={`${ev.new_status}-${idx}`}
                        className="resident-event"
                      >
                        <span className="timeline-dot" />
                        <div>
                          <strong>{String(ev.new_status).replace('_', ' ')}</strong>
                          <small>
                            {ev.note || ''} ·{' '}
                            {ev.created_at
                              ? new Date(ev.created_at).toLocaleString()
                              : 'Recently'}
                          </small>
                        </div>
                      </div>
                    ))
                  ) : (
                    <p className="timeline-empty">
                      Updates from the ward team will appear here.
                    </p>
                  )}
                </div>
              </section>
            )}

            <div className="privacy-banner">
              <ShieldCheck size={20} />
              <span>
                <strong>Your information is protected</strong>
                <small>
                  We blur faces and number plates and never publish your contact details.
                </small>
              </span>
              <a href="#about">
                Learn more <ArrowUpRight size={14} />
              </a>
            </div>
          </>
        )}
      </main>
    </div>
  );
}
