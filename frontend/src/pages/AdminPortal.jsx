import React, { useState, useEffect } from 'react';
import {
  CircleAlert,
  ChevronRight,
  MapPin,
  Check,
  ArrowUpRight,
  ShieldCheck
} from 'lucide-react';
import PortalHeader from '../components/layout/PortalHeader';
import EvidenceImage from '../components/common/EvidenceImage';
import CameraMonitoringTab from '../components/admin/CameraMonitoringTab';
import MunicipalOpsTab from '../components/admin/MunicipalOpsTab';
import {
  API_BASE_URL,
  FALLBACK_REPORTS,
  authService,
  reportService
} from '../services/api';

const DEFAULT_REPORT = {
  id: 'No active reports',
  image: '',
  annotated_image: null,
  score: 0,
  status: 'submitted',
  category: '',
  area: '',
  time: '',
  sender: '',
  phone: '',
  ai_estimation_mode: null,
  ai_visible_area_pct: null,
  ai_class_counts: {},
  ai_detections: [],
  ai_warning: null
};

export default function AdminPortal({ onBack }) {
  const [reports, setReports] = useState([]);
  const [selectedReport, setSelectedReport] = useState(DEFAULT_REPORT);
  const [events, setEvents] = useState([]);
  const [statusFilter, setStatusFilter] = useState('All reports');
  const [error, setError] = useState('');
  const [showOriginal, setShowOriginal] = useState(false);
  const [activeTab, setActiveTab] = useState('reports');

  const handleLogout = () => {
    authService
      .logout('cb_admin_session')
      .catch(() => {})
      .finally(() => {
        localStorage.removeItem('cb_admin_session');
        onBack();
      });
  };

  const transformReport = (item) => {
    let clsCounts = {};
    try {
      clsCounts =
        typeof item.ai_class_counts === 'string'
          ? JSON.parse(item.ai_class_counts)
          : item.ai_class_counts || {};
    } catch (_) {}

    let dets = [];
    try {
      dets =
        typeof item.ai_detections_json === 'string'
          ? JSON.parse(item.ai_detections_json)
          : item.ai_detections_json || [];
    } catch (_) {}

    const statusFormatted =
      item.status === 'in_progress'
        ? 'In progress'
        : item.status.charAt(0).toUpperCase() + item.status.slice(1);

    return {
      ...item,
      id: item.case_id,
      title: item.category,
      area: item.location_label,
      sender: item.sender_name || 'Resident',
      phone: item.sender_phone || 'Masked contact',
      score:
        item.density_score !== null && item.density_score !== undefined
          ? item.density_score
          : 0,
      severity: item.severity || null,
      ai_status: item.ai_status || null,
      ai_model_id: item.ai_model_id || null,
      ai_detection_count: item.ai_detection_count || 0,
      ai_error_message: item.ai_error_message || null,
      ai_estimation_mode: item.ai_estimation_mode || null,
      ai_visible_area_pct:
        item.ai_visible_area_pct !== null && item.ai_visible_area_pct !== undefined
          ? item.ai_visible_area_pct
          : null,
      ai_warning: item.ai_warning || null,
      ai_class_counts: clsCounts,
      ai_detections: dets,
      status: statusFormatted,
      time: item.created_at
        ? new Date(item.created_at).toLocaleString()
        : 'Recently',
      image: item.evidence_url
        ? `${API_BASE_URL}${item.evidence_url}`
        : FALLBACK_REPORTS[0].image,
      annotated_image: item.annotated_evidence_url
        ? `${API_BASE_URL}${item.annotated_evidence_url}`
        : null
    };
  };

  useEffect(() => {
    reportService
      .getAdminReports()
      .then((res) => {
        const transformed = (res.items || []).map(transformReport);
        setReports(transformed);
        if (transformed.length > 0) {
          setSelectedReport(transformed[0]);
        }
      })
      .catch((err) => setError(err.message));
  }, []);

  useEffect(() => {
    if (!selectedReport?.id || selectedReport.id === 'No active reports') {
      setEvents([]);
      return;
    }
    reportService
      .getReportDetails(selectedReport.id, 'cb_admin_session')
      .then((res) => setEvents(res.events || []))
      .catch(() => setEvents([]));
  }, [selectedReport?.id]);

  const filteredReports =
    statusFilter === 'All reports'
      ? reports
      : reports.filter((r) => r.status === statusFilter);

  const handleStatusChange = async (newStatus) => {
    if (!selectedReport?.id || selectedReport.id === 'No active reports') return;
    try {
      await reportService.updateReportStatus(selectedReport.id, newStatus);
      const displayStatus =
        newStatus === 'in_progress'
          ? 'In progress'
          : newStatus.charAt(0).toUpperCase() + newStatus.slice(1);

      setReports((prev) =>
        prev.map((r) =>
          r.id === selectedReport.id ? { ...r, status: displayStatus } : r
        )
      );
      setSelectedReport((prev) => ({ ...prev, status: displayStatus }));

      const res = await reportService.getReportDetails(
        selectedReport.id,
        'cb_admin_session'
      );
      setEvents(res.events || []);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleReanalyze = async () => {
    if (!selectedReport?.id || selectedReport.id === 'No active reports') return;
    try {
      const res = await reportService.reanalyzeReport(selectedReport.id);
      if (res) {
        const score = res.density_score;
        const status = res.ai_status;
        const severity = res.severity;
        const count = res.detections_count || 0;
        const mode = res.ai_estimation_mode;
        const area = res.ai_visible_area_pct;
        const warning =
          res.ai_warnings && res.ai_warnings.length > 0
            ? res.ai_warnings[0]
            : null;
        const clsCounts = res.ai_class_counts || {};
        const detections =
          (res.ai_result && res.ai_result.valid_garbage_detections) || [];
        const annUrl = `${API_BASE_URL}/api/v1/reports/${selectedReport.id}/annotated-evidence?t=${Date.now()}`;

        const updatedFields = {
          score,
          ai_status: status,
          severity,
          ai_detection_count: count,
          ai_estimation_mode: mode,
          ai_visible_area_pct: area,
          ai_warning: warning,
          ai_class_counts: clsCounts,
          ai_detections: detections,
          annotated_image: annUrl
        };

        setSelectedReport((prev) => ({ ...prev, ...updatedFields }));
        setReports((list) =>
          list.map((r) =>
            r.id === selectedReport.id ? { ...r, ...updatedFields } : r
          )
        );
      }
    } catch (err) {
      setError(err.message || 'Re-analysis failed');
    }
  };

  return (
    <div className="portal-shell admin-portal">
      <PortalHeader mode="admin" onBack={onBack} onLogout={handleLogout} />

      <main className="admin-content">
        {error && (
          <div className="admin-error form-error">
            <CircleAlert size={15} /> {error}
          </div>
        )}

        <div className="admin-topline">
          <div>
            <div className="section-kicker">Operations console</div>
            <h1>
              Good morning, <em>ward team.</em>
            </h1>
            <p>Here is the cleanliness signal across your assigned zones today.</p>
          </div>
          <div className="admin-date">
            <span className="live-dot" /> Live operations
            <br />
            <small>12 October 2026 · 8:42 AM</small>
          </div>
        </div>

        <div className="admin-nav-tabs" role="tablist" aria-label="Admin Operations Sections">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'reports'}
            className={`admin-nav-tab ${activeTab === 'reports' ? 'active' : ''}`}
            onClick={() => setActiveTab('reports')}
          >
            Reports &amp; Triage ({reports.length})
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'cameras'}
            className={`admin-nav-tab ${activeTab === 'cameras' ? 'active' : ''}`}
            onClick={() => setActiveTab('cameras')}
          >
            Bus Camera &amp; Video Monitoring
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'municipal'}
            className={`admin-nav-tab ${activeTab === 'municipal' ? 'active' : ''}`}
            onClick={() => setActiveTab('municipal')}
          >
            Municipal Teams &amp; Analytics
          </button>
        </div>

        {activeTab === 'municipal' ? (
          <MunicipalOpsTab
            reports={reports}
            onReportsChanged={() => {
              reportService.getAdminReports().then((res) => {
                const transformed = (res.items || []).map(transformReport);
                setReports(transformed);
              }).catch(() => {});
            }}
          />
        ) : activeTab === 'cameras' ? (
          <CameraMonitoringTab
            onSelectCaseId={(caseId) => {
              reportService.getAdminReports().then((res) => {
                const transformed = (res.items || []).map(transformReport);
                setReports(transformed);
                const match = transformed.find((r) => r.id === caseId);
                if (match) setSelectedReport(match);
                setActiveTab('reports');
              }).catch((err) => setError(err.message));
            }}
          />
        ) : (
        <>
        <div className="admin-metrics">
          <div>
            <span>New reports</span>
            <strong>18</strong>
            <small className="metric-up">↑ 24% this week</small>
          </div>
          <div>
            <span>Awaiting action</span>
            <strong>07</strong>
            <small>Across 4 wards</small>
          </div>
          <div>
            <span>Average response</span>
            <strong>6.4h</strong>
            <small className="metric-good">↓ 18% this month</small>
          </div>
          <div>
            <span>Routes reporting</span>
            <strong>12/16</strong>
            <small>Bus camera network</small>
          </div>
        </div>

        <div className="admin-layout">
          <section className="complaint-panel">
            <div className="panel-head">
              <div>
                <div className="card-kicker">Inbox</div>
                <h2>Complaint queue</h2>
              </div>
              <span className="queue-count">{reports.length} open</span>
            </div>

            <div className="filter-row">
              <div className="filter-tabs">
                {[
                  'All reports',
                  'Submitted',
                  'Assigned',
                  'In progress',
                  'Resolved'
                ].map((tab) => (
                  <button
                    key={tab}
                    className={statusFilter === tab ? 'active' : ''}
                    onClick={() => setStatusFilter(tab)}
                  >
                    {tab}
                  </button>
                ))}
              </div>
              <button className="filter-button">
                Filters <ChevronRight size={14} />
              </button>
            </div>

            <div className="complaint-list">
              {filteredReports.map((item) => (
                <button
                  key={item.id}
                  className={
                    selectedReport?.id === item.id
                      ? 'complaint-row selected'
                      : 'complaint-row'
                  }
                  onClick={() => setSelectedReport(item)}
                >
                  <EvidenceImage className="complaint-thumb" src={item.image} />
                  <div className="complaint-main">
                    <div>
                      <strong>{item.title}</strong>
                      <span>{item.id}</span>
                    </div>
                    <p>
                      <MapPin size={13} /> {item.area}
                    </p>
                    <small>
                      {item.sender} · {item.time}
                    </small>
                  </div>
                  <span
                    className={`status-pill ${item.status.toLowerCase().replace(' ', '-')}`}
                  >
                    {item.status}
                  </span>
                </button>
              ))}
            </div>
          </section>

          <aside className="detail-panel">
            <div className="detail-head">
              <div>
                <div className="card-kicker">Selected complaint</div>
                <h2>{selectedReport?.id}</h2>
              </div>
              <button className="more-button">•••</button>
            </div>

            {selectedReport?.annotated_image && (
              <div className="evidence-view-toggle">
                <button
                  className={`evidence-toggle-btn ${!showOriginal ? 'active' : ''}`}
                  onClick={() => setShowOriginal(false)}
                >
                  AI Overlay (Boxes & ROI)
                </button>
                <button
                  className={`evidence-toggle-btn ${showOriginal ? 'active' : ''}`}
                  onClick={() => setShowOriginal(true)}
                >
                  Original Photo
                </button>
              </div>
            )}

            <EvidenceImage
              className="evidence-image"
              src={
                !showOriginal && selectedReport?.annotated_image
                  ? selectedReport.annotated_image
                  : selectedReport?.image
              }
            />

            <div className="evidence-overlay">
              <span className="ai-score">
                AI density <strong>{selectedReport?.score}/100</strong>
              </span>
              <span className="verified-chip">
                <Check size={13} /> Evidence attached
              </span>
            </div>

            <div className="detail-section ai-diagnostics-section">
              <div className="detail-title">
                AI Cleanliness & Density Analysis{' '}
                {selectedReport?.ai_estimation_mode && (
                  <span className="mode-badge">
                    {selectedReport.ai_estimation_mode === 'instance_segmentation'
                      ? 'Instance Segmentation'
                      : 'Bounding-Box Union'}
                  </span>
                )}
              </div>

              {selectedReport?.ai_warning && (
                <div className="ai-review-warning">
                  Warning: {selectedReport.ai_warning}
                </div>
              )}

              <dl>
                <div>
                  <dt>Density Score</dt>
                  <dd>
                    {selectedReport?.score !== null && selectedReport?.score !== undefined
                      ? `${selectedReport.score}/100 (${selectedReport.severity || 'Clear'})`
                      : 'Not computed'}
                  </dd>
                </div>
                <div>
                  <dt>Visible Area Coverage</dt>
                  <dd>
                    {selectedReport?.ai_visible_area_pct !== null &&
                    selectedReport?.ai_visible_area_pct !== undefined
                      ? `${selectedReport.ai_visible_area_pct}% of roadside ROI`
                      : '0.0%'}
                  </dd>
                </div>
                <div>
                  <dt>Garbage Items Detected</dt>
                  <dd>{selectedReport?.ai_detection_count || 0} items</dd>
                </div>
                <div>
                  <dt>Estimation Mode</dt>
                  <dd>
                    {selectedReport?.ai_estimation_mode === 'instance_segmentation'
                      ? 'Mask Polygon Union (No Overlap)'
                      : 'Box Area Union (Roadside ROI Fallback)'}
                  </dd>
                </div>
              </dl>

              {selectedReport?.ai_class_counts &&
                Object.keys(selectedReport.ai_class_counts).length > 0 && (
                  <div className="class-breakdown-row">
                    <span className="breakdown-label">Class Breakdown:</span>
                    <div className="class-chips">
                      {Object.entries(selectedReport.ai_class_counts).map(
                        ([cls, cnt]) => (
                          <span key={cls} className={`class-chip ${cls}`}>
                            {cls}: <strong>{cnt}</strong>
                          </span>
                        )
                      )}
                    </div>
                  </div>
                )}

              {selectedReport?.ai_detections &&
                selectedReport.ai_detections.length > 0 && (
                  <div className="detection-items-list">
                    <span className="breakdown-label">
                      Detected Objects & Confidence:
                    </span>
                    <div className="det-pills">
                      {selectedReport.ai_detections.slice(0, 8).map((d, idx) => (
                        <span key={idx} className="det-pill">
                          {d.class_name || d.name || 'item'}{' '}
                          <strong>
                            {Math.round((d.confidence || 0) * 100)}%
                          </strong>
                        </span>
                      ))}
                    </div>
                  </div>
                )}
            </div>

            <div className="detail-section">
              <div className="detail-title">
                Report details{' '}
                <span
                  className={`status-pill ${selectedReport?.status?.toLowerCase().replace(' ', '-')}`}
                >
                  {selectedReport?.status}
                </span>
              </div>
              <dl>
                <div>
                  <dt>Issue type</dt>
                  <dd>{selectedReport?.category}</dd>
                </div>
                <div>
                  <dt>Location</dt>
                  <dd>{selectedReport?.area}</dd>
                </div>
                {selectedReport?.latitude && selectedReport?.longitude && (
                  <div>
                    <dt>GPS Coordinates</dt>
                    <dd>
                      {Number(selectedReport.latitude).toFixed(5)}, {Number(selectedReport.longitude).toFixed(5)}
                      {selectedReport.location_accuracy ? ` (±${Math.round(selectedReport.location_accuracy)}m)` : ''}
                      {selectedReport.location_source ? ` · [${selectedReport.location_source}]` : ''}
                    </dd>
                  </div>
                )}
                <div>
                  <dt>Submitted</dt>
                  <dd>{selectedReport?.time}</dd>
                </div>
              </dl>
            </div>

            <div className="detail-section">
              <div className="detail-title">
                Sender information <ShieldCheck size={15} />
              </div>
              <div className="sender-card">
                <div className="sender-avatar">
                  {(selectedReport?.sender || 'Resident')
                    .split(' ')
                    .map((s) => s[0])
                    .slice(0, 2)
                    .join('')}
                </div>
                <div>
                  <strong>{selectedReport?.sender}</strong>
                  <span>{selectedReport?.phone}</span>
                  <small>Verified resident</small>
                </div>
              </div>
            </div>

            <div className="detail-section">
              <div className="detail-title">
                Response timeline{' '}
                <span className="timeline-count">{events.length || '—'}</span>
              </div>
              {events.length > 0 ? (
                <ol className="timeline-list">
                  {events.map((ev, idx) => (
                    <li key={`${ev.new_status}-${idx}`}>
                      <span className="timeline-dot" />
                      <div>
                        <strong>{String(ev.new_status).replace('_', ' ')}</strong>
                        <small>
                          {ev.note || 'Lifecycle update'} ·{' '}
                          {ev.created_at
                            ? new Date(ev.created_at).toLocaleString()
                            : 'Recently'}
                        </small>
                      </div>
                    </li>
                  ))}
                </ol>
              ) : (
                <p className="timeline-empty">
                  Lifecycle updates will appear here once this report is connected to the ward API.
                </p>
              )}
            </div>

            <div className="detail-actions">
              <button className="outline-button" onClick={handleReanalyze}>
                Re-run AI analysis <Check size={14} />
              </button>
              <button
                className="button-dark"
                onClick={() => handleStatusChange('assigned')}
              >
                Assign to ward team <ArrowUpRight size={15} />
              </button>
              <button
                className="outline-button"
                onClick={() => handleStatusChange('resolved')}
              >
                Mark as resolved <Check size={15} />
              </button>
            </div>
          </aside>
        </div>
        </>
        )}
      </main>
    </div>
  );
}
