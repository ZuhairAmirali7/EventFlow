import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Route, Routes } from 'react-router-dom';
import { vi } from 'vitest';
import Checkout from '@/pages/Checkout';
import { saveReservation } from '@/lib/checkoutState';
import { jsonResponse, renderApp, sampleBooking } from './helpers';

const fetchMock = vi.fn();
const reservation = {
  eventId: 1, eventSlug: 'neon-nights', eventTitle: 'Neon Nights Festival', eventStartsAt: '2030-12-12T15:00:00Z', venue: 'Expo Hall A', city: 'Lahore',
  category: 'music' as const, imageUrl: null, currency: 'USD', lines: [{ tierId: 10, tierName: 'General Admission', unitPriceCents: 2500, quantity: 2 }],
};
const ui = (
  <Routes><Route path="/checkout" element={<Checkout />} /><Route path="/bookings/:ref" element={<p>ticket page</p>} /></Routes>
);
beforeEach(() => { fetchMock.mockReset(); vi.stubGlobal('fetch', fetchMock); saveReservation(reservation); });
afterEach(() => vi.unstubAllGlobals());

describe('Checkout', () => {
  it('labels the payment as simulated and shows server-identical totals', () => {
    renderApp(ui, '/checkout');
    expect(screen.getByText(/Simulated payment\. No card is needed and no money is charged/)).toBeInTheDocument();
    expect(screen.getByText('$52.50')).toBeInTheDocument(); // 5000 + 250 fee
  });

  it('sends an Idempotency-Key and disables double submit', async () => {
    let resolve!: (r: Response) => void;
    fetchMock.mockImplementation(() => new Promise<Response>((r) => { resolve = r; }));
    renderApp(ui, '/checkout');
    const user = userEvent.setup();
    const btn = screen.getByRole('button', { name: /Confirm booking/ });
    await user.click(btn);
    await user.click(btn);
    await user.dblClick(btn);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe('/api/bookings');
    const headers = init.headers as Record<string, string>;
    expect(headers['Idempotency-Key']).toMatch(/^[0-9a-f-]{36}$/);
    expect(JSON.parse(init.body as string)).toEqual({ event_id: 1, items: [{ tier_id: 10, quantity: 2 }], simulate_payment: 'success' });
    expect(screen.getByRole('button', { name: /Processing/ })).toBeDisabled();
    resolve(jsonResponse(sampleBooking(), 201));
    expect(await screen.findByText('ticket page')).toBeInTheDocument();
  });

  it('reuses the same key when retrying after a network error', async () => {
    fetchMock.mockRejectedValueOnce(new TypeError('offline')).mockResolvedValueOnce(jsonResponse(sampleBooking(), 201));
    renderApp(ui, '/checkout');
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: /Confirm booking/ }));
    expect(await screen.findByText('Connection problem')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Retry booking/ }));
    await screen.findByText('ticket page');
    const keys = fetchMock.mock.calls.map((c) => ((c[1] as RequestInit).headers as Record<string, string>)['Idempotency-Key']);
    expect(keys[0]).toBe(keys[1]);
  });

  it('shows the sold-out tier and a way back', async () => {
    fetchMock.mockResolvedValue(jsonResponse({ error: { code: 'SOLD_OUT', message: 'Only 1 left', details: { tier_id: 10 } } }, 409, { 'X-Request-ID': 'rid-9' }));
    renderApp(ui, '/checkout');
    await userEvent.setup().click(screen.getByRole('button', { name: /Confirm booking/ }));
    expect(await screen.findByText('Tickets just sold out')).toBeInTheDocument();
    expect(screen.getByText(/"General Admission"/)).toBeInTheDocument();
    expect(screen.getByText(/request id: rid-9/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Back to the event/ })).toHaveAttribute('href', '/events/neon-nights');
  });

  it('handles PAYMENT_FAILED with a retry flow and a new key', async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ error: { code: 'PAYMENT_FAILED', message: 'Declined (simulated)' } }, 402))
      .mockResolvedValueOnce(jsonResponse(sampleBooking(), 201));
    renderApp(ui, '/checkout');
    const user = userEvent.setup();
    await user.click(screen.getByLabelText('Simulate failed payment'));
    await user.click(screen.getByRole('button', { name: /Confirm booking/ }));
    expect(await screen.findByText('Simulated payment failed')).toBeInTheDocument();
    expect(JSON.parse((fetchMock.mock.calls[0][1] as RequestInit).body as string).simulate_payment).toBe('fail');
    await user.click(screen.getByLabelText('Simulate successful payment'));
    await user.click(screen.getByRole('button', { name: /Confirm booking/ }));
    await waitFor(() => expect(screen.getByText('ticket page')).toBeInTheDocument());
    const keys = fetchMock.mock.calls.map((c) => ((c[1] as RequestInit).headers as Record<string, string>)['Idempotency-Key']);
    expect(keys[0]).not.toBe(keys[1]);
  });
});
