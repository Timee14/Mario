import axios from 'axios';

const API_BASE_URL = 'http://localhost:8000';

const apiClient = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Request interceptor: automatically attach JWT token from localStorage
apiClient.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error),
);

// Response interceptor: handle 401 Unauthorized errors
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response && error.response.status === 401) {
      // Clear expired credentials and notify listeners
      localStorage.removeItem('token');
      localStorage.removeItem('user');
      window.dispatchEvent(new Event('auth:unauthorized'));
    }
    return Promise.reject(error);
  },
);

export default apiClient;

// Auth API helpers
export async function registerUser(username, email, password) {
  const response = await apiClient.post('/auth/register', { username, email, password });
  return response.data;
}

export async function loginUser(username, password) {
  const response = await apiClient.post('/auth/login', { username, password });
  return response.data;
}

export async function getCurrentUser() {
  const response = await apiClient.get('/auth/me');
  return response.data;
}

// Game API helpers
export async function fetchLevels() {
  const response = await apiClient.get('/levels');
  return response.data;
}

export async function startRun(levelId = 1, difficultyUsed = 'normal') {
  const response = await apiClient.post('/runs', {
    level_id: levelId,
    difficulty_used: difficultyUsed,
  });
  return response.data;
}

export async function updateRun(runId, runData) {
  const response = await apiClient.patch(`/runs/${runId}`, runData);
  return response.data;
}

export async function submitRun(runData) {
  const response = await apiClient.post('/runs', runData);
  return response.data;
}

export async function sendTelemetryBatch(runId, events) {
  const response = await apiClient.post('/telemetry/batch', {
    run_id: runId,
    events,
  });
  return response.data;
}

export async function fetchMyRuns() {
  const response = await apiClient.get('/runs/me');
  return response.data;
}

export async function fetchLeaderboard(levelId = null) {
  const url = levelId ? `/leaderboard?level_id=${levelId}` : '/leaderboard';
  const response = await apiClient.get(url);
  return response.data;
}

// Analytics API helpers
export async function fetchAnalyticsSummary(includeSynthetic = true) {
  const response = await apiClient.get('/analytics/summary', {
    params: { include_synthetic: includeSynthetic },
  });
  return response.data;
}

export async function fetchDeathHeatmap(levelId = 1, includeSynthetic = true) {
  const params = { include_synthetic: includeSynthetic };
  if (levelId) {
    params.level_id = levelId;
  }
  const response = await apiClient.get('/analytics/death-heatmap', { params });
  return response.data;
}

// ML Difficulty API helper
export async function fetchRecommendedDifficulty() {
  const response = await apiClient.get('/ml/difficulty', { timeout: 2000 });
  return response.data;
}

