import React, { useState, useEffect, useCallback } from 'react';
import {
  Users,
  MapPin,
  CheckCircle2,
  RotateCcw,
  Download,
  AlertTriangle,
  Upload
} from 'lucide-react';
import { API_BASE_URL, municipalService } from '../../services/api';
import EvidenceImage from '../common/EvidenceImage';

export default function MunicipalOpsTab({ reports = [], onReportsChanged }) {
  const [wards, setWards] = useState([]);
  const [teams, setTeams] = useState([]);
  const [analytics, setAnalytics] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  // Forms
  const [wardForm, setWardForm] = useState({ ward_id: '', ward_name: '', zone_name: '' });
  const [teamForm, setTeamForm] = useState({ team_name: '', ward_id: '', supervisor_name: '', contact_phone: '' });

  // Assignment & Cleanup state
  const [selectedCaseId, setSelectedCaseId] = useState('');
  const [assignTeamId, setAssignTeamId] = useState('');
  const [assignPriority, setAssignPriority] = useState('normal');
  const [officerNotes, setOfficerNotes] = useState('');
  const [afterFile, setAfterFile] = useState(null);
  const [cleanupNotes, setCleanupNotes] = useState('');
  const [afterPreviewUrl, setAfterPreviewUrl] = useState('');
  const [verifyNote, setVerifyNote] = useState('');

  const loadAll = useCallback(async () => {
    setError('');
    try {
      const [wRes, tRes, aRes] = await Promise.all([
        municipalService.listWards(),
        municipalService.listTeams(),
        municipalService.getAnalyticsSummary()
      ]);
      setWards(wRes.items || []);
      setTeams(tRes.items || []);
      setAnalytics(aRes);
      if (!selectedCaseId && reports.length > 0) {
        setSelectedCaseId(reports[0].id);
      }
    } catch (err) {
      setError(err.message || 'Unable to load municipal operations data.');
    } finally {
      setLoading(false);
    }
  }, [reports, selectedCaseId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleCreateWard = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    try {
      await municipalService.createWard(wardForm);
      setWardForm({ ward_id: '', ward_name: '', zone_name: '' });
      setSuccess('Ward saved.');
      await loadAll();
    } catch (err) {
      setError(err.message || 'Failed to save ward.');
    }
  };

  const handleCreateTeam = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    try {
      await municipalService.createTeam(teamForm);
      setTeamForm({ team_name: '', ward_id: '', supervisor_name: '', contact_phone: '' });
      setSuccess('Municipal team created.');
      await loadAll();
    } catch (err) {
      setError(err.message || 'Failed to create team.');
    }
  };

  const handleAssign = async (e) => {
    e.preventDefault();
    if (!selectedCaseId || !assignTeamId) {
      setError('Select both a report and a municipal team.');
      return;
    }
    setError('');
    setSuccess('');
    try {
      await municipalService.assignReport(selectedCaseId, {
        team_id: assignTeamId,
        priority: assignPriority,
        officer_notes: officerNotes
      });
      setSuccess(`Assigned ${selectedCaseId} to team ${assignTeamId}.`);
      setOfficerNotes('');
      await loadAll();
      if (onReportsChanged) onReportsChanged();
    } catch (err) {
      setError(err.message || 'Assignment failed.');
    }
  };

  const handleUploadCleanup = async (e) => {
    e.preventDefault();
    if (!selectedCaseId || !afterFile) {
      setError('Select a report and an after-cleanup photo.');
      return;
    }
    setError('');
    setSuccess('');
    try {
      const fd = new FormData();
      fd.append('after_photo', afterFile);
      fd.append('cleanup_notes', cleanupNotes || 'Cleanup completed');
      const res = await municipalService.uploadCleanupEvidence(selectedCaseId, fd);
      if (res.verification?.after_evidence_url) {
        setAfterPreviewUrl(`${API_BASE_URL}${res.verification.after_evidence_url}`);
      }
      setAfterFile(null);
      setSuccess(`Cleanup evidence uploaded for ${selectedCaseId} (awaiting verification).`);
      await loadAll();
      if (onReportsChanged) onReportsChanged();
    } catch (err) {
      setError(err.message || 'Cleanup upload failed.');
    }
  };

  const handleVerify = async (decision) => {
    if (!selectedCaseId) return;
    setError('');
    setSuccess('');
    try {
      await municipalService.verifyCleanup(selectedCaseId, decision, verifyNote);
      setSuccess(`Cleanup ${decision === 'approve' ? 'verified & resolved' : 'reopened'} for ${selectedCaseId}.`);
      setVerifyNote('');
      await loadAll();
      if (onReportsChanged) onReportsChanged();
    } catch (err) {
      setError(err.message || 'Verification failed.');
    }
  };

  const handleExportCsv = async () => {
    setError('');
    try {
      const csvText = await municipalService.downloadCsvExport();
      const blob = new Blob([csvText], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'clean_bengaluru_reports.csv';
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err.message || 'CSV export failed.');
    }
  };

  const selectedRep = reports.find((r) => r.id === selectedCaseId);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      {error && (
        <div className="error-banner" style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <AlertTriangle size={16} /> {error}
        </div>
      )}
      {success && <div className="success-banner">{success}</div>}

      {/* Live Analytics Strip */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
        <div className="portal-stats" style={{ flex: 1, gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))' }}>
          <div className="stat-box"><span>Total reports</span><strong>{analytics?.total_reports ?? 0}</strong></div>
          <div className="stat-box"><span>Open</span><strong>{analytics?.open_reports ?? 0}</strong></div>
          <div className="stat-box"><span>Resolved</span><strong>{analytics?.resolved_reports ?? 0}</strong></div>
          <div className="stat-box"><span>Avg density</span><strong>{analytics?.average_density_score ?? 0}</strong></div>
        </div>
        <button type="button" className="button-dark" onClick={handleExportCsv}>
          <Download size={15} /> Export CSV
        </button>
      </div>

      {/* Wards & Teams */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '20px' }}>
        <div style={{ background: '#fff', border: '1px solid #e2e4df', borderRadius: '6px', padding: '16px' }}>
          <h3 style={{ marginTop: 0, display: 'flex', alignItems: 'center', gap: '8px' }}>
            <MapPin size={18} /> Wards ({wards.length})
          </h3>
          <form onSubmit={handleCreateWard} style={{ display: 'grid', gap: '8px', marginBottom: '12px' }}>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
              <input required placeholder="Ward ID (WARD-151)" value={wardForm.ward_id} onChange={(e) => setWardForm({ ...wardForm, ward_id: e.target.value })} />
              <input required placeholder="Ward Name (Koramangala)" value={wardForm.ward_name} onChange={(e) => setWardForm({ ...wardForm, ward_name: e.target.value })} />
            </div>
            <input placeholder="Zone (South)" value={wardForm.zone_name} onChange={(e) => setWardForm({ ...wardForm, zone_name: e.target.value })} />
            <button type="submit" className="outline-button">Save Ward</button>
          </form>
          {loading ? <p>Loading...</p> : wards.length === 0 ? <p style={{ color: '#6b7280' }}>No wards configured.</p> : (
            <ul style={{ margin: 0, paddingLeft: '18px', fontSize: '13px' }}>
              {wards.map((w) => <li key={w.ward_id}><strong>{w.ward_id}</strong> — {w.ward_name} ({w.zone_name || 'Unzoned'})</li>)}
            </ul>
          )}
        </div>

        <div style={{ background: '#fff', border: '1px solid #e2e4df', borderRadius: '6px', padding: '16px' }}>
          <h3 style={{ marginTop: 0, display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Users size={18} /> Municipal Teams ({teams.length})
          </h3>
          <form onSubmit={handleCreateTeam} style={{ display: 'grid', gap: '8px', marginBottom: '12px' }}>
            <input required placeholder="Team Name (Koramangala Squad)" value={teamForm.team_name} onChange={(e) => setTeamForm({ ...teamForm, team_name: e.target.value })} />
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
              <select value={teamForm.ward_id} onChange={(e) => setTeamForm({ ...teamForm, ward_id: e.target.value })}>
                <option value="">Any Ward</option>
                {wards.map((w) => <option key={w.ward_id} value={w.ward_id}>{w.ward_name}</option>)}
              </select>
              <input placeholder="Supervisor" value={teamForm.supervisor_name} onChange={(e) => setTeamForm({ ...teamForm, supervisor_name: e.target.value })} />
            </div>
            <button type="submit" className="outline-button">Create Team</button>
          </form>
          {teams.length === 0 ? <p style={{ color: '#6b7280' }}>No municipal teams yet.</p> : (
            <ul style={{ margin: 0, paddingLeft: '18px', fontSize: '13px' }}>
              {teams.map((t) => <li key={t.team_id}><strong>{t.team_name}</strong> ({t.team_id}) · Ward: {t.ward_id || 'All'}</li>)}
            </ul>
          )}
        </div>
      </div>

      {/* Incident Assignment & Cleanup Verification */}
      <div style={{ background: '#fff', border: '1px solid #e2e4df', borderRadius: '6px', padding: '16px' }}>
        <h3 style={{ marginTop: 0 }}>Assignment &amp; Cleanup Verification</h3>
        <div style={{ display: 'grid', gap: '12px', marginBottom: '16px' }}>
          <select value={selectedCaseId} onChange={(e) => { setSelectedCaseId(e.target.value); setAfterPreviewUrl(''); }}>
            <option value="">Select Report / Incident...</option>
            {reports.map((r) => (
              <option key={r.id} value={r.id}>
                {r.id} · {r.area} · {r.status} (Score {r.score})
              </option>
            ))}
          </select>

          <form onSubmit={handleAssign} style={{ display: 'grid', gridTemplateColumns: '2fr 1fr 2fr auto', gap: '8px', alignItems: 'center' }}>
            <select value={assignTeamId} onChange={(e) => setAssignTeamId(e.target.value)}>
              <option value="">Select Team...</option>
              {teams.map((t) => <option key={t.team_id} value={t.team_id}>{t.team_name}</option>)}
            </select>
            <select value={assignPriority} onChange={(e) => setAssignPriority(e.target.value)}>
              <option value="low">Low</option>
              <option value="normal">Normal</option>
              <option value="high">High</option>
              <option value="urgent">Urgent</option>
            </select>
            <input placeholder="Officer notes..." value={officerNotes} onChange={(e) => setOfficerNotes(e.target.value)} />
            <button type="submit" className="button-dark">Assign Team</button>
          </form>

          <form onSubmit={handleUploadCleanup} style={{ display: 'grid', gridTemplateColumns: '2fr 2fr auto', gap: '8px', alignItems: 'center' }}>
            <input type="file" accept="image/jpeg,image/png,image/webp" onChange={(e) => setAfterFile(e.target.files?.[0] || null)} />
            <input placeholder="Cleanup notes..." value={cleanupNotes} onChange={(e) => setCleanupNotes(e.target.value)} />
            <button type="submit" className="outline-button"><Upload size={14} /> Upload After Photo</button>
          </form>
        </div>

        {/* Before / After Comparison & Verification */}
        {selectedRep && (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '12px', marginBottom: '12px' }}>
            <div>
              <div style={{ fontSize: '12px', fontWeight: 600, marginBottom: '4px' }}>Before Evidence</div>
              <EvidenceImage src={selectedRep.image} sessionKey="cb_admin_session" alt="Before cleanup" style={{ width: '100%', height: '160px', objectFit: 'cover', borderRadius: '4px' }} />
            </div>
            <div>
              <div style={{ fontSize: '12px', fontWeight: 600, marginBottom: '4px' }}>After Cleanup Evidence</div>
              {afterPreviewUrl ? (
                <EvidenceImage src={afterPreviewUrl} sessionKey="cb_admin_session" alt="After cleanup" style={{ width: '100%', height: '160px', objectFit: 'cover', borderRadius: '4px' }} />
              ) : (
                <div style={{ height: '160px', border: '1px dashed #cbd5e1', borderRadius: '4px', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#6b7280', fontSize: '12px' }}>
                  Upload after-cleanup photo above
                </div>
              )}
            </div>
          </div>
        )}

        <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', alignItems: 'center' }}>
          <input placeholder="Verification note..." value={verifyNote} onChange={(e) => setVerifyNote(e.target.value)} style={{ flex: 1, minWidth: '200px' }} />
          <button type="button" className="button-primary" onClick={() => handleVerify('approve')}>
            <CheckCircle2 size={14} /> Approve &amp; Resolve
          </button>
          <button type="button" className="outline-button" onClick={() => handleVerify('reopen')}>
            <RotateCcw size={14} /> Reopen
          </button>
        </div>
      </div>
    </div>
  );
}
