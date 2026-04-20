// frontend/src/api.js

const API_BASE_URL = 'http://localhost:8000';

export async function fetchVideos() {
  const res = await fetch(`${API_BASE_URL}/videos`);
  if (!res.ok) throw new Error('Failed to fetch videos');
  return res.json();
}

export async function startVideo(videoName, lineRatio = 0.25) {
  const res = await fetch(`${API_BASE_URL}/video/start`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ video_name: videoName, line_ratio: Number(lineRatio) })
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data.detail || 'Failed to start video');
  }
  return res.json();
}

export async function stopVideo() {
  const res = await fetch(`${API_BASE_URL}/video/stop`, { method: 'POST' });
  if (!res.ok) throw new Error('Failed to stop video');
  return res.json();
}

export async function getVideoStatus() {
  const res = await fetch(`${API_BASE_URL}/video/status`);
  if (!res.ok) throw new Error('Failed to get video status');
  return res.json();
}

export async function fetchAnalytics() {
  const res = await fetch(`${API_BASE_URL}/analytics/summary`);
  if (!res.ok) throw new Error('Failed to fetch analytics');
  return res.json();
}

export async function fetchLogs(limit = 200, level = null) {
  const url = new URL(`${API_BASE_URL}/logs`);
  url.searchParams.append('limit', limit);
  if (level && level !== 'ALL') url.searchParams.append('level', level);
  
  const res = await fetch(url);
  if (!res.ok) throw new Error('Failed to fetch logs');
  return res.json();
}

export async function fetchPlates(query = null) {
  const endpoint = query ? `/plates/search?q=${encodeURIComponent(query)}` : '/plates';
  const res = await fetch(`${API_BASE_URL}${endpoint}`);
  if (!res.ok) throw new Error('Failed to fetch plates');
  return res.json();
}

export async function fetchEvents(limit = 500) {
  const res = await fetch(`${API_BASE_URL}/events?limit=${limit}`);
  if (!res.ok) throw new Error('Failed to fetch events');
  return res.json();
}

export async function clearDatabase() {
  const res = await fetch(`${API_BASE_URL}/database/clear`, { method: 'POST' });
  if (!res.ok) throw new Error('Failed to clear database');
  return res.json();
}

export function createWebSocketUrl() {
  return `ws://localhost:8000/ws/video`;
}
