/**
 * Clean Bengaluru - Centralized API Service Client
 * Handles authenticated & unauthenticated requests, bearer sessions,
 * error serialization, and multipart uploads.
 */

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

export const HOTSPOT_LOCATIONS = [
  { name: 'Hosur Road underpass', area: 'Adugodi', score: 82, state: 'Critical', color: '#e56c4d' },
  { name: 'Outer Ring Road', area: 'Bellandur', score: 68, state: 'High', color: '#e6a44f' },
  { name: '8th Main, Koramangala', area: 'Koramangala', score: 41, state: 'Moderate', color: '#6fae84' }
];

export const FALLBACK_REPORTS = [
  {
    id: 'CB-2026-01482',
    title: 'Roadside garbage accumulation',
    area: '8th Main, Koramangala',
    sender: 'Saksham Kulkarni',
    phone: '+91 98••• ••421',
    score: 41,
    status: 'Assigned',
    time: '12 min ago',
    category: 'Roadside garbage',
    image: 'https://images.unsplash.com/photo-1532996122724-e3c354a0b15b?auto=format&fit=crop&w=900&q=80'
  },
  {
    id: 'CB-2026-01477',
    title: 'Illegal dumping near service road',
    area: 'Outer Ring Road, Bellandur',
    sender: 'Rishikesh V Reddy',
    phone: '+91 91••• ••008',
    score: 68,
    status: 'New',
    time: '24 min ago',
    category: 'Illegal dumping',
    image: 'https://images.unsplash.com/photo-1605600659908-0ef719419d41?auto=format&fit=crop&w=900&q=80'
  },
  {
    id: 'CB-2026-01465',
    title: 'Overflowing community bin',
    area: 'Hosur Road underpass, Adugodi',
    sender: 'N Shreyas Adithya',
    phone: '+91 90••• ••572',
    score: 82,
    status: 'In progress',
    time: '41 min ago',
    category: 'Overflowing bin',
    image: 'https://images.unsplash.com/photo-1530587191325-3db32d826c18?auto=format&fit=crop&w=900&q=80'
  }
];

/**
 * Standard unauthenticated POST JSON request
 */
export async function postJson(endpoint, data) {
  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data)
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(result.detail || 'Unable to complete this request.');
  }
  return result;
}

/**
 * Authenticated API request with Bearer session token
 */
export async function apiRequest(endpoint, options = {}, sessionKey = 'cb_session') {
  const token = localStorage.getItem(sessionKey);
  const headers = new Headers(options.headers || {});
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    ...options,
    credentials: 'include',
    headers
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || 'Unable to load this information.');
  }
  return data;
}

/**
 * Authentication Service
 */
export const authService = {
  async register(payload) {
    return postJson('/api/v1/auth/register', payload);
  },

  async login(email, password) {
    return postJson('/api/v1/auth/login', { email, password });
  },

  async adminLogin(email, password) {
    return postJson('/api/v1/auth/admin-login', { email, password });
  },

  async logout(sessionKey = 'cb_session') {
    return apiRequest('/api/v1/auth/logout', { method: 'POST' }, sessionKey);
  },

  async getMe(sessionKey = 'cb_session') {
    return apiRequest('/api/v1/me', {}, sessionKey);
  }
};

/**
 * Report & Civic Incidents Service
 */
export const reportService = {
  async getMyReports() {
    return apiRequest('/api/v1/reports/mine', {}, 'cb_session');
  },

  async getAdminReports() {
    return apiRequest('/api/v1/reports', {}, 'cb_admin_session');
  },

  async getReportDetails(caseId, sessionKey = 'cb_session') {
    return apiRequest(`/api/v1/reports/${caseId}`, {}, sessionKey);
  },

  async submitReport(formData) {
    return apiRequest('/api/v1/reports', { method: 'POST', body: formData }, 'cb_session');
  },

  async submitPublicReport(formData) {
    const token = getStoredToken('cb_session');
    const headers = {};
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }
    const response = await fetch(`${API_BASE_URL}/api/v1/reports`, {
      method: 'POST',
      headers,
      body: formData
    });
    if (!response.ok) {
      const err = await response.json().catch(() => ({}));
      throw new Error(err.detail || 'The report could not be submitted right now.');
    }
    return response.json();
  },

  async updateReportStatus(caseId, status) {
    return apiRequest(
      `/api/v1/reports/${caseId}/status`,
      {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status })
      },
      'cb_admin_session'
    );
  },

  async reanalyzeReport(caseId) {
    return apiRequest(
      `/api/v1/reports/${caseId}/reanalyze`,
      { method: 'POST' },
      'cb_admin_session'
    );
  },

  async getHotspots(params = {}) {
    const cleanParams = {};
    for (const [k, v] of Object.entries(params)) {
      if (v !== undefined && v !== null && v !== '' && v !== 'all') {
        cleanParams[k] = v;
      }
    }
    const query = new URLSearchParams(cleanParams).toString();
    const endpoint = query ? `/api/v1/hotspots?${query}` : '/api/v1/hotspots';
    const response = await fetch(`${API_BASE_URL}${endpoint}`);
    if (!response.ok) {
      throw new Error('Unable to retrieve hotspots');
    }
    return response.json();
  },

  async getHotspotDetails(hotspotId) {
    const response = await fetch(`${API_BASE_URL}/api/v1/hotspots/${hotspotId}`);
    if (!response.ok) {
      throw new Error('Unable to retrieve hotspot details');
    }
    return response.json();
  }
};


/**
 * Bus Camera Registry, Video Processing Jobs & Incidents Service (Admin)
 */
export const cameraService = {
  async getOverview() {
    return apiRequest('/api/v1/cameras/overview', {}, 'cb_admin_session');
  },

  async listCameras({ search = '', status = 'all', operator = 'all' } = {}) {
    const q = new URLSearchParams();
    if (search) q.set('search', search);
    if (status && status !== 'all') q.set('status', status);
    if (operator && operator !== 'all') q.set('operator', operator);
    const qs = q.toString();
    return apiRequest(qs ? `/api/v1/cameras?${qs}` : '/api/v1/cameras', {}, 'cb_admin_session');
  },

  async registerCamera(payload) {
    return apiRequest(
      '/api/v1/cameras',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      },
      'cb_admin_session'
    );
  },

  async updateCamera(cameraId, payload) {
    return apiRequest(
      `/api/v1/cameras/${cameraId}`,
      {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      },
      'cb_admin_session'
    );
  },

  async getCameraDetail(cameraId) {
    return apiRequest(`/api/v1/cameras/${cameraId}`, {}, 'cb_admin_session');
  },

  async uploadVideo(formData) {
    const token = localStorage.getItem('cb_admin_session');
    const headers = {};
    if (token) headers['Authorization'] = `Bearer ${token}`;
    const response = await fetch(`${API_BASE_URL}/api/v1/videos/upload`, {
      method: 'POST',
      credentials: 'include',
      headers,
      body: formData
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || 'Video upload failed.');
    }
    return data;
  },

  async listJobs(cameraId = null) {
    const ep = cameraId ? `/api/v1/videos/jobs?camera_id=${encodeURIComponent(cameraId)}` : '/api/v1/videos/jobs';
    return apiRequest(ep, {}, 'cb_admin_session');
  },

  async getJobDetail(jobId) {
    return apiRequest(`/api/v1/videos/jobs/${jobId}`, {}, 'cb_admin_session');
  },

  async cancelJob(jobId) {
    return apiRequest(`/api/v1/videos/jobs/${jobId}/cancel`, { method: 'POST' }, 'cb_admin_session');
  },

  async listIncidents(cameraId = null) {
    const ep = cameraId
      ? `/api/v1/cameras/incidents/list?camera_id=${encodeURIComponent(cameraId)}`
      : '/api/v1/cameras/incidents/list';
    return apiRequest(ep, {}, 'cb_admin_session');
  }
};


/**
 * Municipal Wards, Teams, Assignment, Cleanup Verification & Analytics Service (Admin)
 */
export const municipalService = {
  async listWards() {
    return apiRequest('/api/v1/municipal/wards', {}, 'cb_admin_session');
  },
  async createWard(payload) {
    return apiRequest(
      '/api/v1/municipal/wards',
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) },
      'cb_admin_session'
    );
  },
  async listTeams() {
    return apiRequest('/api/v1/municipal/teams', {}, 'cb_admin_session');
  },
  async createTeam(payload) {
    return apiRequest(
      '/api/v1/municipal/teams',
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) },
      'cb_admin_session'
    );
  },
  async assignReport(caseId, payload) {
    return apiRequest(
      `/api/v1/municipal/reports/${caseId}/assign`,
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) },
      'cb_admin_session'
    );
  },
  async uploadCleanupEvidence(caseId, formData) {
    const token = localStorage.getItem('cb_admin_session');
    const headers = {};
    if (token) headers['Authorization'] = `Bearer ${token}`;
    const response = await fetch(`${API_BASE_URL}/api/v1/municipal/reports/${caseId}/cleanup-evidence`, {
      method: 'POST',
      credentials: 'include',
      headers,
      body: formData
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || 'Cleanup upload failed.');
    return data;
  },
  async verifyCleanup(caseId, decision, note = '') {
    return apiRequest(
      `/api/v1/municipal/reports/${caseId}/verify-cleanup`,
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ decision, note }) },
      'cb_admin_session'
    );
  },
  async getAnalyticsSummary() {
    return apiRequest('/api/v1/analytics/summary', {}, 'cb_admin_session');
  },
  async downloadCsvExport(params = {}) {
    const q = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) {
      if (v && v !== 'all') q.set(k, v);
    }
    const qs = q.toString();
    const token = localStorage.getItem('cb_admin_session');
    const headers = {};
    if (token) headers['Authorization'] = `Bearer ${token}`;
    const response = await fetch(`${API_BASE_URL}/api/v1/analytics/export.csv${qs ? `?${qs}` : ''}`, {
      credentials: 'include',
      headers
    });
    if (!response.ok) throw new Error('CSV export failed.');
    return response.text();
  }
};
