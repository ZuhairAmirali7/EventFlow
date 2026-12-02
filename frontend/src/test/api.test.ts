import { vi } from 'vitest';
import { api, ApiError, downloadCsv, setUnauthorizedHandler, tokenStore } from '@/lib/api';
import { jsonResponse } from './helpers';

const fetchMock = vi.fn();
beforeEach(() => { fetchMock.mockReset(); vi.stubGlobal('fetch', fetchMock); });
afterEach(() => { vi.unstubAllGlobals(); });

describe('api client', () => {
  it('adds the bearer token and parses success', async () => {
    tokenStore.set('abc');
    fetchMock.mockResolvedValue(jsonResponse({ id: 1, email: 'a@b.c', name: 'A', role: 'attendee' }));
    const me = await api.me();
    expect(me.role).toBe('attendee');
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer abc');
  });

  it('parses the {error:{code,message}} shape and exposes X-Request-ID', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ error: { code: 'SOLD_OUT', message: 'Sold out', details: { tier_id: 10 } } }, 409, { 'X-Request-ID': 'req-123' }));
    const err = await api.getEvent(1).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 409, code: 'SOLD_OUT', message: 'Sold out', requestId: 'req-123', details: { tier_id: 10 } });
  });

  it('turns network failures into NETWORK_ERROR', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'));
    await expect(api.categories()).rejects.toMatchObject({ code: 'NETWORK_ERROR', status: 0 });
  });

  it('on 401 clears the token and invokes the unauthorized redirect handler', async () => {
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    tokenStore.set('expired');
    fetchMock.mockResolvedValue(jsonResponse({ error: { code: 'UNAUTHORIZED', message: 'Expired' } }, 401));
    await expect(api.myBookings()).rejects.toMatchObject({ code: 'UNAUTHORIZED' });
    expect(tokenStore.get()).toBeNull();
    expect(handler).toHaveBeenCalledTimes(1);
  });

  it('does not redirect on login 401 (bad credentials)', async () => {
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    fetchMock.mockResolvedValue(jsonResponse({ error: { code: 'UNAUTHORIZED', message: 'Bad credentials' } }, 401));
    await expect(api.login({ email: 'a@b.c', password: 'x' })).rejects.toBeInstanceOf(ApiError);
    expect(handler).not.toHaveBeenCalled();
  });

  it('sends the Idempotency-Key header when creating a booking', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ reference: 'EF-1' }, 201));
    await api.createBooking({ event_id: 1, items: [{ tier_id: 2, quantity: 1 }], simulate_payment: 'success' }, 'key-12345678');
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect((init.headers as Record<string, string>)['Idempotency-Key']).toBe('key-12345678');
    expect(init.method).toBe('POST');
  });
});

describe('CSV export', () => {
  it('fetches with the auth header and filters, then downloads the blob', async () => {
    tokenStore.set('tok');
    fetchMock.mockResolvedValue(new Response('reference,event\nEF-1,X', { status: 200, headers: { 'Content-Type': 'text/csv' } }));
    const createUrl = vi.fn(() => 'blob:mock'); const revoke = vi.fn();
    Object.assign(URL, { createObjectURL: createUrl, revokeObjectURL: revoke });
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined);
    await downloadCsv({ q: 'ayesha', status: 'confirmed', event_id: 3 });
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe('/api/organizer/reports.csv?q=ayesha&status=confirmed&event_id=3');
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer tok');
    expect(createUrl).toHaveBeenCalledTimes(1);
    expect(click).toHaveBeenCalledTimes(1);
    click.mockRestore();
  });
});
