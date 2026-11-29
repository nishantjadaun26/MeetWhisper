import { Meeting, MeetingDetail, JobProgress, SearchResultItem, AskCitation, AskResponse, MeetingAnalysis, TranscriptSegment } from '../types/meeting';
import { AuthResponse, AuthProvidersConfig, LoginPayload, RegisterPayload, User } from '../types/auth';

function resolveApiBase(): string {
  const raw = (import.meta.env.VITE_API_URL || '').trim().replace(/\/+$/, '');
  if (!raw) return 'http://localhost:8000';
  if (/^https?:\/\//i.test(raw)) return raw;
  return `https://${raw}`;
}

const API_BASE = resolveApiBase();
const CSRF_COOKIE_NAME = 'mw_csrf_token';
const TOKEN_STORAGE_KEY = 'mw_access_token';

export function getStoredToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

function setStoredToken(token?: string | null): void {
  if (!token) return;
  try {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } catch {
    // Ignore storage errors in restricted contexts
  }
}

function clearStoredToken(): void {
  try {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {
    // Ignore storage errors in restricted contexts
  }
}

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
      if (!res.ok) return false;
      const data = await res.json().catch(() => null);
      if (data?.access_token) {
        setStoredToken(data.access_token);
      }
      return true;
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
  const token = getStoredToken();
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }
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
    clearStoredToken();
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
  diarization_enabled?: boolean;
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
  const data: AuthResponse = await res.json();
  setStoredToken(data.access_token);
  return data;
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
  const data: AuthResponse = await res.json();
  setStoredToken(data.access_token);
  return data;
}

export async function fetchCurrentUser(): Promise<User> {
  const res = await apiFetch('/api/auth/me');
  if (!res.ok) {
    throw new Error('Session expired');
  }
  return res.json();
}

export async function logoutUser(): Promise<void> {
  clearStoredToken();
  await apiFetch('/api/auth/logout', { method: 'POST' }, false).catch(() => {});
}

export async function deleteAccount(): Promise<void> {
  const res = await apiFetch('/api/auth/me', { method: 'DELETE' });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to delete account');
  }
  clearStoredToken();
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
  const data: AuthResponse = await res.json();
  setStoredToken(data.access_token);
  return data;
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

export async function updateMeetingTitle(meetingId: string, title: string): Promise<Meeting> {
  const res = await apiFetch(`/api/meetings/${meetingId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to update meeting title');
  }
  return res.json();
}

export async function renameSpeakers(
  meetingId: string,
  mapping: Record<string, string>
): Promise<{ status: string; speaker_map_json: Record<string, string> }> {
  const res = await apiFetch(`/api/meetings/${meetingId}/speakers`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ mapping }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to rename speakers');
  }
  return res.json();
}

export async function updateTranscriptSegment(
  meetingId: string,
  segmentId: string,
  text: string
): Promise<TranscriptSegment> {
  const res = await apiFetch(`/api/meetings/${meetingId}/segments/${segmentId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to update transcript segment');
  }
  return res.json();
}

export async function updateMeetingAnalysis(
  meetingId: string,
  payload: Partial<Pick<MeetingAnalysis, 'executive_summary' | 'decisions_json' | 'action_items_json' | 'open_questions_json'>>
): Promise<MeetingAnalysis> {
  const res = await apiFetch(`/api/meetings/${meetingId}/analysis`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to update analysis');
  }
  return res.json();
}

export async function askMeeting(
  question: string,
  meetingId?: string,
  onCitations?: (citations: AskCitation[]) => void,
  onToken?: (chunk: string) => void
): Promise<AskResponse> {
  const path = meetingId ? `/api/meetings/${meetingId}/ask` : '/api/ask';
  const useStream = Boolean(onToken);
  const res = await apiFetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, top_k: 5, stream: useStream }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to ask question');
  }

  if (!useStream || !res.body) {
    return res.json();
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let citations: AskCitation[] = [];
  let fullAnswer = '';

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split('\n\n');
    buffer = parts.pop() || '';
    for (const part of parts) {
      const eventMatch = part.match(/^event:\s*(.+)$/m);
      const dataMatch = part.match(/^data:\s*(.+)$/m);
      if (!eventMatch || !dataMatch) continue;
      const evt = eventMatch[1].trim();
      const payload = JSON.parse(dataMatch[1]);
      if (evt === 'citations') {
        citations = payload;
        onCitations?.(citations);
      } else if (evt === 'token') {
        fullAnswer += payload.text;
        onToken?.(payload.text);
      } else if (evt === 'done' && !fullAnswer) {
        fullAnswer = payload.answer || '';
      }
    }
  }

  return { answer: fullAnswer.trim(), citations };
}

export function getAudioUrl(meetingId: string): string {
  return `${API_BASE}/api/meetings/${meetingId}/audio`;
}

export function subscribeJobProgress(
  jobId: string,
  onProgress: (progress: JobProgress) => void,
  onError?: (err: unknown) => void
): () => void {
  let closed = false;
  let pollTimer: number | null = null;
  let consecutivePollErrors = 0;

  const stopPolling = () => {
    if (pollTimer !== null) {
      window.clearInterval(pollTimer);
      pollTimer = null;
    }
  };

  const isTerminal = (status: string) =>
    status === 'completed' || status === 'failed' || status === 'cancelled';

  const startPolling = () => {
    if (closed || pollTimer !== null) return;
    const pollOnce = async () => {
      if (closed) return;
      try {
        const res = await apiFetch(`/api/jobs/${jobId}`);
        if (!res.ok) {
          throw new Error(`Job status check failed (${res.status})`);
        }
        consecutivePollErrors = 0;
        const data: JobProgress = await res.json();
        onProgress(data);
        if (isTerminal(data.status)) {
          closed = true;
          stopPolling();
        }
      } catch (err) {
        consecutivePollErrors += 1;
        if (consecutivePollErrors >= 5) {
          closed = true;
          stopPolling();
          if (onError) onError(err);
        }
      }
    };
    void pollOnce();
    pollTimer = window.setInterval(() => {
      void pollOnce();
    }, 1500);
  };

  const eventSource = new EventSource(`${API_BASE}/api/jobs/${jobId}/stream`, {
    withCredentials: true,
  });

  eventSource.addEventListener('progress', (event) => {
    if (closed) return;
    try {
      const data: JobProgress = JSON.parse(event.data);
      onProgress(data);
      if (isTerminal(data.status)) {
        closed = true;
        stopPolling();
        eventSource.close();
      }
    } catch (e) {
      console.error('Failed to parse SSE event data', e);
    }
  });

  eventSource.onerror = () => {
    eventSource.close();
    if (!closed) {
      // Fall back to authenticated Bearer polling when cross-site cookies/SSE fail
      startPolling();
    }
  };

  return () => {
    closed = true;
    stopPolling();
    eventSource.close();
  };
}
