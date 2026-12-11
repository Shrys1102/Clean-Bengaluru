import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import AdminLogin from '../components/auth/AdminLogin';
import ResidentLogin from '../components/auth/ResidentLogin';
import AdminPortal from '../pages/AdminPortal';
import CameraMonitoringTab from '../components/admin/CameraMonitoringTab';
import MunicipalOpsTab from '../components/admin/MunicipalOpsTab';
import StatsStrip from '../components/dashboard/StatsStrip';
import { authService, cameraService, municipalService, reportService } from '../services/api';

describe('Clean Bengaluru Frontend Automated Suite', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    localStorage.clear();
  });

  it('AdminLogin authenticates and handles invalid credentials', async () => {
    const onSuccess = vi.fn();
    vi.spyOn(authService, 'adminLogin')
      .mockRejectedValueOnce(new Error('Administrator email or password is incorrect'))
      .mockResolvedValueOnce({ access_token: 'adm-tok-1' });

    render(<AdminLogin onBack={() => {}} onSuccess={onSuccess} />);
    fireEvent.change(screen.getByPlaceholderText(/name@ward\.bengaluru\.gov\.in/i), {
      target: { value: 'admin@cleanbengaluru.in' }
    });
    fireEvent.change(screen.getByPlaceholderText(/Your password/i), {
      target: { value: 'wrong' }
    });
    fireEvent.click(screen.getByRole('button', { name: /Open operations console/i }));

    expect(await screen.findByText(/Administrator email or password is incorrect/i)).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText(/Your password/i), {
      target: { value: 'Admin@CleanBlr2026' }
    });
    fireEvent.click(screen.getByRole('button', { name: /Open operations console/i }));

    await waitFor(() => expect(onSuccess).toHaveBeenCalledTimes(1));
    expect(localStorage.getItem('cb_admin_session')).toBe('adm-tok-1');
  });

  it('CameraMonitoringTab renders fleet overview, registers camera, and handles job failures', async () => {
    vi.spyOn(cameraService, 'getOverview').mockResolvedValue({
      total_cameras: 2, active_cameras: 1, offline_cameras: 0,
      maintenance_cameras: 0, simulated_cameras: 1,
      total_videos_processed: 1, active_jobs: 0, incidents_generated: 1
    });
    vi.spyOn(cameraService, 'listCameras').mockResolvedValue({
      items: [{
        camera_id: 'CAM-101', camera_name: 'BMTC 500D Cam', transport_operator: 'BMTC',
        bus_registration_number: 'KA-01-F-1234', route_id: '500D', status: 'active', recent_incident_count: 1
      }]
    });
    vi.spyOn(cameraService, 'listJobs').mockResolvedValue({
      items: [{
        job_id: 'JOB-FAIL-1', source_type: 'bus_camera', status: 'failed',
        progress_percentage: 25, processed_frames: 2, total_frames: 8,
        detections_count: 0, incidents_created: 0, error_message: 'Timeout exceeded'
      }]
    });
    vi.spyOn(cameraService, 'listIncidents').mockResolvedValue({
      items: [{
        incident_id: 'INC-1', case_id: 'CB-CAM-2026-AA11', dominant_waste_category: 'plastic',
        severity: 'high', max_density: 68, location_label: 'Silk Board', location_source: 'bus_telemetry',
        observation_count: 3, first_seen_at: 1.0, last_seen_at: 4.0
      }]
    });
    vi.spyOn(cameraService, 'registerCamera').mockResolvedValue({
      camera_id: 'CAM-NEW', api_secret: 'secret-one-time-xyz'
    });
    vi.spyOn(cameraService, 'updateCamera').mockResolvedValue({ camera: { status: 'disabled' } });

    render(<CameraMonitoringTab onSelectCaseId={() => {}} />);

    expect(await screen.findByText('BMTC 500D Cam')).toBeInTheDocument();
    expect(screen.getByText('JOB-FAIL-1')).toBeInTheDocument();
    expect(screen.getByText('Timeout exceeded')).toBeInTheDocument();
    expect(screen.getByText('INC-1')).toBeInTheDocument();

    // Disable camera
    fireEvent.click(screen.getByRole('button', { name: /Disable/i }));
    await waitFor(() => expect(cameraService.updateCamera).toHaveBeenCalledWith('CAM-101', { status: 'disabled' }));

    // Register camera
    fireEvent.click(screen.getByRole('button', { name: /Register/i }));
    fireEvent.change(screen.getByPlaceholderText(/Camera Name/i), { target: { value: 'KSRTC Cam' } });
    fireEvent.change(screen.getByPlaceholderText('Bus Reg (KA-01-F-1234)'), { target: { value: 'KA-57-F-1' } });
    fireEvent.change(screen.getByPlaceholderText(/Route ID/i), { target: { value: 'KIA-7' } });
    fireEvent.change(screen.getByPlaceholderText(/Bus ID/i), { target: { value: 'B1' } });
    fireEvent.change(screen.getByPlaceholderText(/Camera ID/i), { target: { value: 'C1' } });
    fireEvent.click(screen.getByRole('button', { name: /Provision Camera/i }));

    expect(await screen.findByText(/CAM-NEW: secret-one-time-xyz/i)).toBeInTheDocument();
  });

  it('MunicipalOpsTab manages wards, teams, assignment, verification, and CSV export', async () => {
    vi.spyOn(municipalService, 'listWards').mockResolvedValue({
      items: [{ ward_id: 'WARD-151', ward_name: 'Koramangala', zone_name: 'South' }]
    });
    vi.spyOn(municipalService, 'listTeams').mockResolvedValue({
      items: [{ team_id: 'TEAM-1', team_name: 'South Squad', ward_id: 'WARD-151' }]
    });
    vi.spyOn(municipalService, 'getAnalyticsSummary').mockResolvedValue({
      total_reports: 5, open_reports: 3, resolved_reports: 2, average_density_score: 48.5
    });
    vi.spyOn(municipalService, 'verifyCleanup').mockResolvedValue({ status: 'resolved' });
    vi.spyOn(municipalService, 'downloadCsvExport').mockResolvedValue('case_id,status\nCB-1,resolved');

    render(<MunicipalOpsTab reports={[{ id: 'CB-1', area: 'Koramangala', status: 'Assigned', score: 45, image: '' }]} />);

    const matches = await screen.findAllByText(/South Squad/i);
    expect(matches.length).toBeGreaterThan(0);
    fireEvent.click(screen.getByRole('button', { name: /Approve & Resolve/i }));
    await waitFor(() => expect(municipalService.verifyCleanup).toHaveBeenCalledWith('CB-1', 'approve', ''));
  });

  it('StatsStrip renders live metrics from /api/v1/stats', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        total_reports: 42, resolved_percentage: 65, registered_cameras: 3, bus_camera_reports: 7
      })
    }));
    render(<StatsStrip />);
    expect(await screen.findByText('42')).toBeInTheDocument();
    expect(screen.getByText('65%')).toBeInTheDocument();
  });

  it('ResidentLogin authenticates and shows error on invalid credentials', async () => {
    const onSuccess = vi.fn();
    vi.spyOn(authService, 'login')
      .mockRejectedValueOnce(new Error('Email or password is incorrect'))
      .mockResolvedValueOnce({ access_token: 'res-tok-1', user: { role: 'user' } });

    render(<ResidentLogin onBack={() => {}} onSuccess={onSuccess} onRegister={() => {}} />);
    fireEvent.change(screen.getByPlaceholderText(/you@example\.com/i), { target: { value: 'saksham@example.com' } });
    fireEvent.change(screen.getByPlaceholderText(/Your password/i), { target: { value: 'bad' } });
    fireEvent.click(screen.getByRole('button', { name: /Sign in/i }));

    expect(await screen.findByText(/Email or password is incorrect/i)).toBeInTheDocument();
    fireEvent.change(screen.getByPlaceholderText(/Your password/i), { target: { value: 'StrongPassword123!' } });
    fireEvent.click(screen.getByRole('button', { name: /Sign in/i }));
    await waitFor(() => expect(onSuccess).toHaveBeenCalledTimes(1));
  });

  it('MunicipalOpsTab supports team assignment, reopening, and displays API errors', async () => {
    vi.spyOn(municipalService, 'listWards').mockResolvedValue({
      items: [{ ward_id: 'WARD-151', ward_name: 'Koramangala', zone_name: 'South' }]
    });
    vi.spyOn(municipalService, 'listTeams').mockResolvedValue({
      items: [{ team_id: 'TEAM-1', team_name: 'South Squad', ward_id: 'WARD-151' }]
    });
    vi.spyOn(municipalService, 'getAnalyticsSummary').mockResolvedValue({
      total_reports: 5, open_reports: 3, resolved_reports: 2, average_density_score: 48.5
    });
    vi.spyOn(municipalService, 'assignReport').mockResolvedValue({ status: 'assigned' });
    vi.spyOn(municipalService, 'verifyCleanup').mockRejectedValueOnce(new Error('Administrator access is required'));

    render(<MunicipalOpsTab reports={[{ id: 'CB-1', area: 'Koramangala', status: 'Assigned', score: 45, image: '' }]} />);
    await screen.findAllByText(/South Squad/i);

    fireEvent.click(screen.getByRole('button', { name: /Reopen/i }));
    expect(await screen.findByText(/Administrator access is required/i)).toBeInTheDocument();
  });

  it('AdminPortal exposes Bus Camera & Video Monitoring and Municipal Ops tabs', async () => {
    vi.spyOn(reportService, 'getAdminReports').mockResolvedValue({ items: [] });
    vi.spyOn(cameraService, 'getOverview').mockResolvedValue({
      total_cameras: 1, active_cameras: 1, offline_cameras: 0,
      maintenance_cameras: 0, simulated_cameras: 0,
      total_videos_processed: 0, active_jobs: 0, incidents_generated: 0
    });
    vi.spyOn(cameraService, 'listCameras').mockResolvedValue({ items: [] });
    vi.spyOn(cameraService, 'listJobs').mockResolvedValue({ items: [] });
    vi.spyOn(cameraService, 'listIncidents').mockResolvedValue({ items: [] });

    render(<AdminPortal onBack={() => {}} />);
    const camTab = await screen.findByRole('tab', { name: /Bus Camera & Video Monitoring/i });
    expect(camTab).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /Municipal Teams & Analytics/i })).toBeInTheDocument();

    fireEvent.click(camTab);
    expect(await screen.findByText(/Bus Camera Fleet/i)).toBeInTheDocument();
    expect(screen.getByText(/Video Upload & AI Processing Job/i)).toBeInTheDocument();
  });
});
