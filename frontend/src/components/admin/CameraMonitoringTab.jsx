import React, { useState, useEffect, useCallback } from 'react';
import {
  Camera,
  Video,
  RefreshCw,
  Plus,
  Play,
  Square,
  AlertTriangle,
  CheckCircle2,
  MapPin
} from 'lucide-react';
import { API_BASE_URL, cameraService } from '../../services/api';
import EvidenceImage from '../common/EvidenceImage';

export default function CameraMonitoringTab({ onSelectCaseId }) {
  const [overview, setOverview] = useState(null);
  const [aiDiag, setAiDiag] = useState(null);
  const [cameras, setCameras] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [incidents, setIncidents] = useState([]);
  const [selectedJobDetail, setSelectedJobDetail] = useState(null);
  const [showOriginalObs, setShowOriginalObs] = useState(false);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // Register Camera form
  const [showRegister, setShowRegister] = useState(false);
  const [newCamSecret, setNewCamSecret] = useState('');
  const [camForm, setCamForm] = useState({
    camera_name: '',
    transport_operator: 'BMTC',
    bus_registration_number: '',
    bus_identifier: '',
    camera_identifier: '',
    route_id: '',
    route_name: '',
    status: 'active'
  });

  // Video upload form
  const [videoFile, setVideoFile] = useState(null);
  const [videoCameraId, setVideoCameraId] = useState('');
  const [samplingStrategy, setSamplingStrategy] = useState('fixed_time');
  const [sampleInterval, setSampleInterval] = useState('1.0');
  const [locationLabel, setLocationLabel] = useState('Bengaluru Bus Corridor');
  const [manualLat, setManualLat] = useState('');
  const [manualLng, setManualLng] = useState('');
  const [uploading, setUploading] = useState(false);

  const loadAll = useCallback(async () => {
    setError('');
    try {
      const [ov, camRes, jobRes, incRes, diagRes] = await Promise.all([
        cameraService.getOverview(),
        cameraService.listCameras({ search, status: statusFilter }),
        cameraService.listJobs(),
        cameraService.listIncidents(),
        fetch(`${API_BASE_URL}/api/v1/ai/diagnostics`, {
          credentials: 'include',
          headers: localStorage.getItem('cb_admin_session')
            ? { Authorization: `Bearer ${localStorage.getItem('cb_admin_session')}` }
            : {}
        }).then((r) => (r.ok ? r.json() : null)).catch(() => null)
      ]);
      setOverview(ov);
      setCameras(camRes.items || []);
      setJobs(jobRes.items || []);
      setIncidents(incRes.items || []);
      if (diagRes) setAiDiag(diagRes);
    } catch (err) {
      setError(err.message || 'Unable to load camera monitoring data.');
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  // Poll active jobs every 2 seconds when any job is running
  useEffect(() => {
    const hasRunning = jobs.some((j) =>
      ['queued', 'validating', 'processing', 'consolidating'].includes(j.status)
    );
    if (!hasRunning) return;
    const timer = setInterval(() => {
      loadAll();
      if (selectedJobDetail?.job?.job_id) {
        cameraService
          .getJobDetail(selectedJobDetail.job.job_id)
          .then(setSelectedJobDetail)
          .catch(() => {});
      }
    }, 2000);
    return () => clearInterval(timer);
  }, [jobs, loadAll, selectedJobDetail?.job?.job_id]);

  const handleRegisterCamera = async (e) => {
    e.preventDefault();
    setError('');
    setNewCamSecret('');
    try {
      const created = await cameraService.registerCamera(camForm);
      if (created.api_secret) {
        setNewCamSecret(`${created.camera_id}: ${created.api_secret}`);
      }
      setCamForm({
        camera_name: '',
        transport_operator: 'BMTC',
        bus_registration_number: '',
        bus_identifier: '',
        camera_identifier: '',
        route_id: '',
        route_name: '',
        status: 'active'
      });
      await loadAll();
    } catch (err) {
      setError(err.message || 'Failed to register camera.');
    }
  };

  const handleToggleCameraStatus = async (cam) => {
    const nextStatus = cam.status === 'disabled' ? 'active' : 'disabled';
    try {
      await cameraService.updateCamera(cam.camera_id, { status: nextStatus });
      await loadAll();
    } catch (err) {
      setError(err.message || 'Failed to update camera.');
    }
  };

  const handleVideoUpload = async (e) => {
    e.preventDefault();
    if (!videoFile) {
      setError('Please select a video file (.mp4, .mov, .avi, .mkv, .webm).');
      return;
    }
    setUploading(true);
    setError('');
    try {
      const fd = new FormData();
      fd.append('video', videoFile);
      if (videoCameraId) fd.append('camera_id', videoCameraId);
      fd.append('sampling_strategy', samplingStrategy);
      fd.append('sample_interval_sec', sampleInterval || '1.0');
      fd.append('location_label', locationLabel || 'Bengaluru Bus Corridor');
      if (manualLat && manualLng) {
        fd.append('latitude', manualLat);
        fd.append('longitude', manualLng);
      }
      const res = await cameraService.uploadVideo(fd);
      setVideoFile(null);
      await loadAll();
      if (res.job?.job_id) {
        const detail = await cameraService.getJobDetail(res.job.job_id);
        setSelectedJobDetail(detail);
      }
    } catch (err) {
      setError(err.message || 'Video upload failed.');
    } finally {
      setUploading(false);
    }
  };

  const handleCancelJob = async (jobId) => {
    try {
      await cameraService.cancelJob(jobId);
      await loadAll();
    } catch (err) {
      setError(err.message || 'Unable to cancel job.');
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      {error && (
        <div className="error-banner" style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <AlertTriangle size={16} /> {error}
        </div>
      )}

      {newCamSecret && (
        <div className="success-banner" style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: '4px' }}>
          <strong>Camera Provisioned — Save One-Time HMAC Secret (never shown again):</strong>
          <code style={{ fontSize: '12px', wordBreak: 'break-all' }}>{newCamSecret}</code>
        </div>
      )}

      {/* AI Model Status Bar */}
      {aiDiag && (
        <div style={{ background: aiDiag.detector?.primary_loaded ? '#f0f7f2' : '#fef2f2', border: `1px solid ${aiDiag.detector?.primary_loaded ? '#bbf7d0' : '#fecaca'}`, borderRadius: '6px', padding: '10px 14px', fontSize: '12px', display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '8px' }}>
          <div>
            <strong>AI Model:</strong> {aiDiag.detector?.model_id} ({aiDiag.active_version || 'v1.0.0-baseline'}) ·{' '}
            <strong>Status:</strong> {aiDiag.detector?.primary_loaded ? 'Loaded & Ready' : 'Unavailable'} ·{' '}
            <strong>Device:</strong> {aiDiag.detector?.device || 'cpu'}
          </div>
          {aiDiag.detector?.load_error && <div style={{ color: '#dc2626' }}>{aiDiag.detector.load_error}</div>}
        </div>
      )}

      {/* Fleet Overview Cards */}
      <div className="portal-stats" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))' }}>
        <div className="stat-box"><span>Total cameras</span><strong>{overview?.total_cameras ?? 0}</strong></div>
        <div className="stat-box"><span>Active</span><strong>{overview?.active_cameras ?? 0}</strong></div>
        <div className="stat-box"><span>Offline / Maint</span><strong>{(overview?.offline_cameras ?? 0) + (overview?.maintenance_cameras ?? 0)}</strong></div>
        <div className="stat-box"><span>Simulated</span><strong>{overview?.simulated_cameras ?? 0}</strong></div>
        <div className="stat-box"><span>Videos processed</span><strong>{overview?.total_videos_processed ?? 0}</strong></div>
        <div className="stat-box"><span>Active jobs</span><strong>{overview?.active_jobs ?? 0}</strong></div>
        <div className="stat-box"><span>Incidents</span><strong>{overview?.incidents_generated ?? 0}</strong></div>
      </div>

      {/* Camera Registry & Video Upload Grid */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))', gap: '20px' }}>
        {/* Camera Registry */}
        <div style={{ background: '#fff', border: '1px solid #e2e4df', borderRadius: '6px', padding: '16px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px' }}>
            <h3 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Camera size={18} /> Bus Camera Fleet
            </h3>
            <div style={{ display: 'flex', gap: '8px' }}>
              <button type="button" className="outline-button" onClick={loadAll}>
                <RefreshCw size={14} /> Refresh
              </button>
              <button type="button" className="button-dark" onClick={() => setShowRegister((v) => !v)}>
                <Plus size={14} /> Register
              </button>
            </div>
          </div>

          {showRegister && (
            <form onSubmit={handleRegisterCamera} style={{ display: 'grid', gap: '8px', marginBottom: '14px', padding: '12px', background: '#f7f8f5', borderRadius: '4px' }}>
              <input required placeholder="Camera Name (e.g. BMTC 500D Curb)" value={camForm.camera_name} onChange={(e) => setCamForm({ ...camForm, camera_name: e.target.value })} />
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
                <select value={camForm.transport_operator} onChange={(e) => setCamForm({ ...camForm, transport_operator: e.target.value })}>
                  <option value="BMTC">BMTC</option>
                  <option value="KSRTC">KSRTC</option>
                  <option value="TEST_DEMO">TEST_DEMO (Simulated)</option>
                </select>
                <select value={camForm.status} onChange={(e) => setCamForm({ ...camForm, status: e.target.value })}>
                  <option value="active">Active</option>
                  <option value="simulated">Simulated</option>
                  <option value="maintenance">Maintenance</option>
                </select>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
                <input required placeholder="Bus Reg (KA-01-F-1234)" value={camForm.bus_registration_number} onChange={(e) => setCamForm({ ...camForm, bus_registration_number: e.target.value })} />
                <input required placeholder="Route ID (500D)" value={camForm.route_id} onChange={(e) => setCamForm({ ...camForm, route_id: e.target.value })} />
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
                <input required placeholder="Bus ID (BUS-01)" value={camForm.bus_identifier} onChange={(e) => setCamForm({ ...camForm, bus_identifier: e.target.value })} />
                <input required placeholder="Camera ID (CAM-L1)" value={camForm.camera_identifier} onChange={(e) => setCamForm({ ...camForm, camera_identifier: e.target.value })} />
              </div>
              <button type="submit" className="button-primary">Provision Camera & Generate Secret</button>
            </form>
          )}

          <div style={{ display: 'flex', gap: '8px', marginBottom: '12px' }}>
            <input
              placeholder="Search route, bus reg, name..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              style={{ flex: 1 }}
            />
            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="all">All statuses</option>
              <option value="active">Active</option>
              <option value="simulated">Simulated</option>
              <option value="offline">Offline</option>
              <option value="maintenance">Maintenance</option>
              <option value="disabled">Disabled</option>
            </select>
          </div>

          {loading ? (
            <p>Loading cameras...</p>
          ) : cameras.length === 0 ? (
            <p style={{ color: '#6b7280' }}>No cameras registered yet.</p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', maxHeight: '300px', overflowY: 'auto' }}>
              {cameras.map((cam) => (
                <div key={cam.camera_id} style={{ border: '1px solid #e5e7eb', borderRadius: '4px', padding: '10px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div>
                    <strong>{cam.camera_name}</strong>{' '}
                    <span className="status-pill">{cam.transport_operator}</span>{' '}
                    <span className={`status-pill ${cam.status}`}>{cam.status.toUpperCase()}</span>
                    <div style={{ fontSize: '12px', color: '#4b5563', marginTop: '2px' }}>
                      Reg: {cam.bus_registration_number} · Route: {cam.route_id} · Incidents: {cam.recent_incident_count ?? 0}
                    </div>
                  </div>
                  <button type="button" className="outline-button" onClick={() => handleToggleCameraStatus(cam)}>
                    {cam.status === 'disabled' ? 'Enable' : 'Disable'}
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Video Upload & Job Launcher */}
        <div style={{ background: '#fff', border: '1px solid #e2e4df', borderRadius: '6px', padding: '16px' }}>
          <h3 style={{ marginTop: 0, display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Video size={18} /> Video Upload & AI Processing Job
          </h3>
          <form onSubmit={handleVideoUpload} style={{ display: 'grid', gap: '10px' }}>
            <input type="file" accept="video/mp4,video/quicktime,video/x-msvideo,video/x-matroska,video/webm" onChange={(e) => setVideoFile(e.target.files?.[0] || null)} />
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
              <select value={videoCameraId} onChange={(e) => setVideoCameraId(e.target.value)}>
                <option value="">Standalone Video (No Camera)</option>
                {cameras.map((c) => (
                  <option key={c.camera_id} value={c.camera_id}>
                    {c.camera_name} ({c.status})
                  </option>
                ))}
              </select>
              <select value={samplingStrategy} onChange={(e) => setSamplingStrategy(e.target.value)}>
                <option value="fixed_time">Fixed Time Interval</option>
                <option value="fixed_frame">Fixed Frame Interval</option>
                <option value="adaptive">Adaptive Scene Change</option>
              </select>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 2fr', gap: '8px' }}>
              <input type="number" step="0.5" min="0.5" max="30" value={sampleInterval} onChange={(e) => setSampleInterval(e.target.value)} placeholder="Interval (s)" />
              <input value={locationLabel} onChange={(e) => setLocationLabel(e.target.value)} placeholder="Corridor / Location Label" />
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
              <input type="number" step="any" value={manualLat} onChange={(e) => setManualLat(e.target.value)} placeholder="Optional Lat (e.g. 12.9352)" />
              <input type="number" step="any" value={manualLng} onChange={(e) => setManualLng(e.target.value)} placeholder="Optional Lng (e.g. 77.6245)" />
            </div>
            <button type="submit" className="button-primary" disabled={uploading}>
              <Play size={15} /> {uploading ? 'Uploading & Queuing...' : 'Start Video Analysis Job'}
            </button>
          </form>
        </div>
      </div>

      {/* Processing Jobs Monitor */}
      <div style={{ background: '#fff', border: '1px solid #e2e4df', borderRadius: '6px', padding: '16px' }}>
        <h3 style={{ marginTop: 0 }}>Video Processing Jobs ({jobs.length})</h3>
        {jobs.length === 0 ? (
          <p style={{ color: '#6b7280' }}>No video processing jobs yet.</p>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
            {jobs.map((job) => (
              <div key={job.job_id} style={{ border: '1px solid #e5e7eb', borderRadius: '4px', padding: '10px' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px' }}>
                  <div>
                    <strong>{job.job_id}</strong> · <span className="status-pill">{job.source_type}</span> · <strong>{job.status}</strong> ({job.progress_percentage}%)
                    <div style={{ fontSize: '12px', color: '#4b5563' }}>
                      Frames: {job.processed_frames}/{job.total_frames} · Frames w/ Detections: {job.frames_with_detections ?? 0} · Detections: {job.detections_count} · Incidents: {job.incidents_created}
                    </div>
                    {job.ai_status && (
                      <div style={{ fontSize: '11px', color: job.ai_status === 'model_unavailable' ? '#dc2626' : '#4b5563', marginTop: '2px' }}>
                        AI Status: <strong>{job.ai_status}</strong>
                        {job.ai_status === 'completed_zero_detections' ? ' (Inference executed; 0 waste objects exceeded confidence/ROI thresholds)' : ''}
                      </div>
                    )}
                  </div>
                  <div style={{ display: 'flex', gap: '8px' }}>
                    <button
                      type="button"
                      className="outline-button"
                      onClick={() => cameraService.getJobDetail(job.job_id).then(setSelectedJobDetail).catch((e) => setError(e.message))}
                    >
                      Inspect
                    </button>
                    {['queued', 'validating', 'processing'].includes(job.status) && (
                      <button type="button" className="outline-button" onClick={() => handleCancelJob(job.job_id)}>
                        <Square size={12} /> Cancel
                      </button>
                    )}
                  </div>
                </div>
                <div style={{ height: '6px', background: '#e5e7eb', borderRadius: '3px', marginTop: '8px', overflow: 'hidden' }}>
                  <div style={{ width: `${job.progress_percentage || 0}%`, height: '100%', background: job.status === 'failed' ? '#dc2626' : '#16a34a' }} />
                </div>
                {job.error_message && <div style={{ color: '#dc2626', fontSize: '12px', marginTop: '4px' }}>{job.error_message}</div>}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Selected Job Observations & Camera Incidents Explorer */}
      {selectedJobDetail && (
        <div style={{ background: '#fff', border: '1px solid #e2e4df', borderRadius: '6px', padding: '16px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px', marginBottom: '10px' }}>
            <h3 style={{ margin: 0 }}>
              Job {selectedJobDetail.job?.job_id} — Sampled Observations ({selectedJobDetail.observations?.length || 0})
            </h3>
            <button type="button" className="outline-button" onClick={() => setShowOriginalObs((v) => !v)}>
              {showOriginalObs ? 'Show Annotated (YOLO + ROI)' : 'Show Original Frames'}
            </button>
          </div>
          <div style={{ fontSize: '11px', color: '#4b5563', background: '#f7f8f5', padding: '8px 10px', borderRadius: '4px', marginBottom: '12px' }}>
            <strong>Metric Definitions:</strong> <strong>Detection Confidence</strong> = per-box model score ·{' '}
            <strong>Garbage Density (0–100)</strong> = <code>0.4×min(count/10,1) + 0.6×min(ROI_area_coverage,1)</code> (2D visual coverage, not mass) ·{' '}
            <strong>Model Accuracy</strong> = <em>Not established (no labeled Bengaluru eval set)</em>.
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(240px, 1fr))', gap: '12px' }}>
            {(selectedJobDetail.observations || []).slice(0, 16).map((obs) => {
              const imgPath = showOriginalObs && obs.original_evidence_rel_path
                ? obs.original_evidence_rel_path
                : obs.evidence_rel_path;
              let classes = [];
              let confs = [];
              try { classes = JSON.parse(obs.detected_classes_json || '[]'); } catch (_) {}
              try { confs = JSON.parse(obs.confidence_values_json || '[]'); } catch (_) {}
              const bd = obs.density_breakdown || {};
              return (
                <div key={obs.observation_id} style={{ border: '1px solid #e5e7eb', borderRadius: '4px', padding: '8px', fontSize: '12px' }}>
                  {imgPath && (
                    <EvidenceImage
                      src={`${API_BASE_URL}${imgPath}`}
                      sessionKey="cb_admin_session"
                      alt={obs.observation_id}
                      style={{ width: '100%', height: '120px', objectFit: 'cover', borderRadius: '4px', marginBottom: '6px' }}
                    />
                  )}
                  <div><strong>t={obs.timestamp_sec}s</strong> (frame {obs.frame_index})</div>
                  <div>Density: <strong>{obs.density_score ?? 0}/100</strong> · Severity: <strong>{obs.severity || 'low'}</strong></div>
                  {bd.visible_garbage_percentage !== undefined && (
                    <div style={{ fontSize: '11px', color: '#4b5563' }}>
                      ROI Coverage: {bd.visible_garbage_percentage}% (cnt_r={bd.count_ratio}, area_r={bd.area_ratio})
                    </div>
                  )}
                  {classes.length > 0 && (
                    <div style={{ fontSize: '11px', color: '#1f4437' }}>
                      Predictions: {classes.map((c, i) => `${c} (${Math.round((confs[i] || 0) * 100)}%)`).join(', ')}
                    </div>
                  )}
                  <div style={{ color: '#6b7280', fontSize: '11px' }}>GPS: {obs.location_source || 'unlocated'}</div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Consolidated Camera Incidents */}
      <div style={{ background: '#fff', border: '1px solid #e2e4df', borderRadius: '6px', padding: '16px' }}>
        <h3 style={{ marginTop: 0, display: 'flex', alignItems: 'center', gap: '8px' }}>
          <CheckCircle2 size={18} /> Consolidated Camera Incidents ({incidents.length})
        </h3>
        {incidents.length === 0 ? (
          <p style={{ color: '#6b7280' }}>No consolidated camera incidents generated yet.</p>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            {incidents.map((inc) => (
              <div key={inc.incident_id} style={{ border: '1px solid #e5e7eb', borderRadius: '4px', padding: '10px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <div>
                  <strong>{inc.incident_id}</strong> {inc.case_id ? `→ ${inc.case_id}` : ''} · <span>{inc.dominant_waste_category}</span> · <strong>{inc.severity}</strong> (max {inc.max_density})
                  <div style={{ fontSize: '12px', color: '#4b5563' }}>
                    <MapPin size={12} style={{ verticalAlign: 'middle' }} /> {inc.location_label} ({inc.location_source}) · {inc.observation_count} observations ({inc.first_seen_at}s–{inc.last_seen_at}s)
                  </div>
                </div>
                {inc.case_id && onSelectCaseId && (
                  <button type="button" className="outline-button" onClick={() => onSelectCaseId(inc.case_id)}>
                    Open Report
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
