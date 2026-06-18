const BASE = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '');

export class ApiError extends Error {
  constructor(message: string, public status: number, public code = 'request_failed', public retryAfter?: number) { super(message); }
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json');
  let response: Response;
  try {
    response = await fetch(`${BASE}${path}`, { ...options, headers, credentials: 'include' });
  } catch {
    throw new ApiError('Cannot reach the API. Check that the backend is running.', 0, 'network_error');
  }
  if (response.status === 204) return undefined as T;
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const message = payload?.error?.message ?? (typeof payload?.detail === 'string' ? payload.detail : null) ?? payload?.detail?.[0]?.msg ?? `Request failed (${response.status})`;
    if (response.status === 401 && !path.includes('/auth/login') && !path.includes('/auth/register')) window.dispatchEvent(new Event('auth:unauthorized'));
    throw new ApiError(message, response.status, payload?.error?.code ?? 'request_failed', Number(response.headers.get('Retry-After')) || undefined);
  }
  return payload as T;
}

export function formatDate(value: string | null, withTime = false): string {
  if (!value) return 'Never';
  return new Intl.DateTimeFormat(undefined, withTime ? { dateStyle: 'medium', timeStyle: 'short' } : { dateStyle: 'medium' }).format(new Date(value));
}

export function urlStatus(url: { is_active: boolean; expires_at: string | null }): 'Active' | 'Inactive' | 'Expired' {
  if (url.expires_at && new Date(url.expires_at) <= new Date()) return 'Expired';
  return url.is_active ? 'Active' : 'Inactive';
}
