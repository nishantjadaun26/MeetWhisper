import { Meeting, MeetingDetail, JobProgress, SearchResultItem } from '../types/meeting';
import { AuthResponse, AuthProvidersConfig, LoginPayload, RegisterPayload, User } from '../types/auth';

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000';
const CSRF_COOKIE_NAME = 'mw_csrf_token';

function getCookie(name: string): string | null {
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

let refreshInFlight: Promise<boolean> | null = null;

async function refreshSession(): Promise<boolean> {
  if (refreshInFlight) return refreshInFlight;
  refreshInFlight = (async () => {
    try {
      const csrf = getCookie(CSRF_COOKIE_NAME);
      const headers: Record<string, string> = {};
      if (csrf) headers['X-CSRF-Token'] = csrf;
      const res = await fetch(`${API_BASE}/api/auth/refresh`, {
        method: 'POST',
        credentials: 'include',
        headers,
      });
      return res.ok;
    } catch {
      return false;
    } finally {
      refreshInFlight = null;
    }
  })();
  return refreshInFlight;
}

async function apiFetch(
  path: string,
  init: RequestInit = {},
  retryOn401 = true
): Promise<Response> {
  const method = (init.method || 'GET').toUpperCase();
  const headers = new Headers(init.headers || {});
  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    const csrf = getCookie(CSRF_COOKIE_NAME);
    if (csrf && !headers.has('X-CSRF-Token')) {
      headers.set('X-CSRF-Token', csrf);
    }
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    credentials: 'include',
    headers,
  });

  if (res.status === 401 && retryOn401 && !path.startsWith('/api/auth/refresh')) {
    const refreshed = await refreshSession();
    if (refreshed) {
      return apiFetch(path, init, false);
    }
    window.dispatchEvent(new CustomEvent('mw:unauthorized'));
  }

  return res;
}

export interface HealthStatus {
  status: string;
  service: string;
  transcriber: string;
  llm_provider: string;
  mock_mode?: boolean;
}

export async function fetchHealth(): Promise<HealthStatus> {
  const res = await fetch(`${API_BASE}/api/health`, { credentials: 'include' });
  if (!res.ok) throw new Error('Health check failed');
  return res.json();
}

export async function registerUser(payload: RegisterPayload): Promise<AuthResponse> {
  const res = await apiFetch('/api/auth/register', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  }, false);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Registration failed');
  }
  return res.json();
}

export async function loginUser(payload: LoginPayload): Promise<AuthResponse> {
  const res = await apiFetch('/api/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  }, false);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Invalid email or password');
  }
  return res.json();
}

export async function fetchCurrentUser(): Promise<User> {
  const res = await apiFetch('/api/auth/me');
  if (!res.ok) {
    throw new Error('Session expired');
  }
  return res.json();
}

export async function logoutUser(): Promise<void> {
  await apiFetch('/api/auth/logout', { method: 'POST' }, false).catch(() => {});
}

export async function deleteAccount(): Promise<void> {
  const res = await apiFetch('/api/auth/me', { method: 'DELETE' });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to delete account');
  }
}

export async function cancelJob(jobId: string): Promise<void> {
  const res = await apiFetch(`/api/jobs/${jobId}/cancel`, { method: 'POST' });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to cancel job');
  }
}

export async function fetchAuthProviders(): Promise<AuthProvidersConfig> {
  const res = await fetch(`${API_BASE}/api/auth/providers`, { credentials: 'include' });
  if (!res.ok) {
    return { google_enabled: false, google_client_id: null };
  }
  return res.json();
}

export async function loginWithGoogle(idToken: string): Promise<AuthResponse> {
  const res = await apiFetch('/api/auth/google', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ id_token: idToken }),
  }, false);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Google Sign-In failed');
  }
  return res.json();
}

export async function verifyEmail(token: string): Promise<{ message: string }> {
  const res = await apiFetch('/api/auth/verify-email', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token }),
  }, false);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Email verification failed');
  }
  return res.json();
}

export async function resendVerification(): Promise<{ message: string }> {
  const res = await apiFetch('/api/auth/resend-verification', { method: 'POST' });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Could not send verification email');
  }
  return res.json();
}

export async function forgotPassword(email: string): Promise<{ message: string }> {
  const res = await apiFetch('/api/auth/forgot-password', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email }),
  }, false);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Could not process password reset request');
  }
  return res.json();
}

export async function resetPassword(token: string, newPassword: string): Promise<{ message: string }> {
  const res = await apiFetch('/api/auth/reset-password', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token, new_password: newPassword }),
  }, false);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Password reset failed');
  }
  return res.json();
}

export async function fetchMeetings(): Promise<Meeting[]> {
  const res = await apiFetch('/api/meetings');
  if (!res.ok) throw new Error('Failed to fetch meetings');
  return res.json();
}

export async function fetchMeetingDetail(id: string): Promise<MeetingDetail> {
  const res = await apiFetch(`/api/meetings/${id}`);
  if (!res.ok) throw new Error('Failed to fetch meeting details');
  return res.json();
}

export async function uploadMeetingAudio(
  file: File,
  title?: string,
  outputMode: 'flowchart' | 'notes' | 'both' = 'both'
): Promise<{ meeting_id: string; job_id: string; output_mode: string }> {
  const formData = new FormData();
  formData.append('file', file);
  if (title) {
    formData.append('title', title);
  }
  formData.append('output_mode', outputMode);

  const res = await apiFetch('/api/meetings/upload', {
    method: 'POST',
    body: formData,
  });

  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}));
    throw new Error(errorData.detail || 'Upload failed');
  }

  return res.json();
}

export async function generateArtifact(
  meetingId: string,
  mode: 'flowchart' | 'notes' | 'both'
): Promise<{ job_id: string; meeting_id: string; mode: string }> {
  const res = await apiFetch(`/api/meetings/${meetingId}/generate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ mode }),
  });

  if (!res.ok) {
    const errorData = await res.json().catch(() => ({}));
    throw new Error(errorData.detail || 'Failed to trigger artifact generation');
  }

  return res.json();
}

export async function deleteMeeting(id: string): Promise<void> {
  const res = await apiFetch(`/api/meetings/${id}`, {
    method: 'DELETE',
  });
  if (!res.ok) throw new Error('Failed to delete meeting');
}

export async function searchMeetings(query: string): Promise<SearchResultItem[]> {
  const res = await apiFetch(`/api/search?q=${encodeURIComponent(query)}`);
  if (!res.ok) throw new Error('Failed to search');
  const data = await res.json();
  return data.results || [];
}

export function getAudioUrl(meetingId: string): string {
  return `${API_BASE}/api/meetings/${meetingId}/audio`;
}

export function subscribeJobProgress(
  jobId: string,
  onProgress: (progress: JobProgress) => void,
  onError?: (err: unknown) => void
): () => void {
  const eventSource = new EventSource(`${API_BASE}/api/jobs/${jobId}/stream`, {
    withCredentials: true,
  });

  eventSource.addEventListener('progress', (event) => {
    try {
      const data: JobProgress = JSON.parse(event.data);
      onProgress(data);
      if (data.status === 'completed' || data.status === 'failed' || data.status === 'cancelled') {
        eventSource.close();
      }
    } catch (e) {
      console.error('Failed to parse SSE event data', e);
    }
  });

  eventSource.onerror = (err) => {
    console.error('SSE connection error:', err);
    if (onError) onError(err);
    eventSource.close();
  };

  return () => {
    eventSource.close();
  };
}
