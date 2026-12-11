import type * as T from './types';

export const TOKEN_KEY = 'ef_token';

export class ApiError extends Error {
  status: number; code: string; details: Record<string, unknown>; requestId: string | null;
  constructor(status: number, code: string, message: string, details: Record<string, unknown> = {}, requestId: string | null = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status; this.code = code; this.details = details; this.requestId = requestId;
  }
}

export const tokenStore = {
  get: (): string | null => { try { return sessionStorage.getItem(TOKEN_KEY); } catch { return null; } },
  set: (t: string) => { try { sessionStorage.setItem(TOKEN_KEY, t); } catch { /* storage unavailable */ } },
  clear: () => { try { sessionStorage.removeItem(TOKEN_KEY); } catch { /* storage unavailable */ } },
};

type UnauthorizedHandler = () => void;
let onUnauthorized: UnauthorizedHandler = () => {
  const next = window.location.pathname + window.location.search;
  if (!window.location.pathname.startsWith('/login')) window.location.assign(`/login?next=${encodeURIComponent(next)}`);
};
export function setUnauthorizedHandler(fn: UnauthorizedHandler) { onUnauthorized = fn; }

function qs(params?: object): string {
  if (!params) return '';
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params as Record<string, unknown>)) {
    if (v === undefined || v === null || v === '') continue;
    sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : '';
}

interface ReqOpts { method?: string; body?: unknown; headers?: Record<string, string>; auth?: boolean; signal?: AbortSignal; skip401?: boolean }

async function toApiError(res: Response): Promise<ApiError> {
  const requestId = res.headers.get('X-Request-ID');
  let code = 'HTTP_ERROR', message = `Request failed (${res.status})`, details: Record<string, unknown> = {};
  try {
    const data = await res.json();
    if (data && typeof data === 'object' && 'error' in data && data.error) {
      code = data.error.code ?? code; message = data.error.message ?? message; details = data.error.details ?? {};
    } else if (data && typeof data === 'object' && 'detail' in data) {
      code = res.status === 422 ? 'VALIDATION_ERROR' : code;
      message = typeof data.detail === 'string' ? data.detail : message;
    }
  } catch { /* non-JSON body */ }
  return new ApiError(res.status, code, message, details, requestId);
}

async function rawRequest(path: string, opts: ReqOpts = {}): Promise<Response> {
  const headers: Record<string, string> = { Accept: 'application/json', ...opts.headers };
  const token = tokenStore.get();
  if (token && opts.auth !== false) headers.Authorization = `Bearer ${token}`;
  let body: BodyInit | undefined;
  if (opts.body !== undefined) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(opts.body); }
  let res: Response;
  try {
    res = await fetch(path, { method: opts.method ?? 'GET', headers, body, signal: opts.signal });
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') throw e;
    throw new ApiError(0, 'NETWORK_ERROR', 'Cannot reach the server. Check your connection and try again.');
  }
  if (!res.ok) {
    const err = await toApiError(res);
    if (res.status === 401 && !opts.skip401) { tokenStore.clear(); onUnauthorized(); }
    throw err;
  }
  return res;
}

export async function request<R>(path: string, opts: ReqOpts = {}): Promise<R> {
  const res = await rawRequest(path, opts);
  if (res.status === 204) return undefined as R;
  return (await res.json()) as R;
}

const post = <R>(p: string, body?: unknown, o: ReqOpts = {}) => request<R>(p, { method: 'POST', body: body ?? {}, ...o });

export const api = {
  // system
  systemInfo: (signal?: AbortSignal) => request<T.SystemInfo>('/api/system/info', { auth: false, signal }),
  healthReady: async (): Promise<{ ok: boolean; body: T.ReadyResponse | null }> => {
    try {
      const res = await fetch('/health/ready', { headers: { Accept: 'application/json' } });
      let body: T.ReadyResponse | null = null;
      try { body = await res.json(); } catch { /* ignore */ }
      return { ok: res.ok, body };
    } catch { return { ok: false, body: null }; }
  },
  // auth
  register: (b: { email: string; password: string; name: string }) => post<T.AuthResponse>('/api/auth/register', b, { auth: false, skip401: true }),
  login: (b: { email: string; password: string }) => post<T.AuthResponse>('/api/auth/login', b, { auth: false, skip401: true }),
  me: () => request<T.User>('/api/auth/me'),
  // events
  listEvents: (f: T.EventFilters) => request<T.Paginated<T.EventSummary>>(`/api/events${qs(f)}`),
  categories: () => request<T.CategoryCount[]>('/api/events/categories'),
  getEvent: (idOrSlug: string | number) => request<T.EventDetail>(`/api/events/${encodeURIComponent(String(idOrSlug))}`),
  // bookings
  createBooking: (body: T.CreateBookingBody, idempotencyKey: string) =>
    post<T.Booking>('/api/bookings', body, { headers: { 'Idempotency-Key': idempotencyKey } }),
  myBookings: (p: { page?: number; page_size?: number } = {}) => request<T.Paginated<T.Booking>>(`/api/me/bookings${qs(p)}`),
  getBooking: (ref: string) => request<T.Booking>(`/api/bookings/${encodeURIComponent(ref)}`),
  cancelBooking: (ref: string) => post<T.Booking>(`/api/bookings/${encodeURIComponent(ref)}/cancel`),
  // files (v0.5.0): direct-to-Blob transfers with short-lived user-delegation SAS URLs
  listFiles: () => request<T.FileList>('/api/files'),
  uploadUrl: (b: { filename: string; size: number; content_type: string }) => post<T.UploadTicket>('/api/files/upload-url', b),
  downloadUrl: (blob: string) => request<{ url: string; expires_in: number }>(`/api/files/download-url${qs({ blob })}`),
  putBlob: async (t: T.UploadTicket, file: File): Promise<void> => {
    let res: Response;
    try { res = await fetch(t.upload_url, { method: 'PUT', headers: t.headers, body: file }); }
    catch { throw new ApiError(0, 'NETWORK_ERROR', 'Upload failed. Check your connection and try again.'); }
    if (!res.ok) throw new ApiError(res.status, 'UPLOAD_FAILED', `Upload was rejected by storage (${res.status})`);
  },
  // organizer
  orgEvents: (p: { page?: number; page_size?: number } = {}) => request<T.Paginated<T.EventDetail>>(`/api/organizer/events${qs(p)}`),
  createEvent: (b: T.EventCreateBody) => post<T.EventDetail>('/api/organizer/events', b),
  updateEvent: (id: number, b: Partial<T.EventInput>) => request<T.EventDetail>(`/api/organizer/events/${id}`, { method: 'PATCH', body: b }),
  publishEvent: (id: number) => post<T.EventDetail>(`/api/organizer/events/${id}/publish`),
  unpublishEvent: (id: number) => post<T.EventDetail>(`/api/organizer/events/${id}/unpublish`),
  putTiers: (id: number, tiers: T.TierInput[]) => request<T.EventDetail>(`/api/organizer/events/${id}/tiers`, { method: 'PUT', body: tiers }),
  dashboard: (days: 7 | 30 | 90) => request<T.Dashboard>(`/api/organizer/dashboard${qs({ days })}`),
  orgBookings: (f: T.BookingFilters) => request<T.Paginated<T.Booking>>(`/api/organizer/bookings${qs(f)}`),
  reportsCsv: async (f: T.BookingFilters): Promise<Blob> => {
    const res = await rawRequest(`/api/organizer/reports.csv${qs(f)}`, { headers: { Accept: 'text/csv' } });
    return res.blob();
  },
  checkIn: (token: string) => post<T.CheckInResponse>('/api/organizer/check-in', { token }),
  activity: (p: { page?: number; page_size?: number } = {}) => request<T.Paginated<T.Activity>>(`/api/organizer/activity${qs(p)}`),
  // admin
  adminOperations: () => request<T.AdminOperations>('/api/admin/operations'),
};

/** Fetch the CSV with the auth header and trigger a browser download. */
export async function downloadCsv(f: T.BookingFilters, filename = 'eventflow-bookings.csv'): Promise<void> {
  const blob = await api.reportsCsv(f);
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url; a.download = filename; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
