import type { ReactElement } from 'react';
import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ToastProvider } from '@/components/ui/Toast';
import { AuthProvider } from '@/lib/auth';
import type { EventSummary, Booking } from '@/lib/types';

export function renderApp(ui: ReactElement, route = '/') {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}><MemoryRouter initialEntries={[route]}><ToastProvider><AuthProvider>{ui}</AuthProvider></ToastProvider></MemoryRouter></QueryClientProvider>,
  );
}

export function jsonResponse(body: unknown, status = 200, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json', ...headers } });
}

export const sampleEvent = (over: Partial<EventSummary> = {}): EventSummary => ({
  id: 1, slug: 'neon-nights', title: 'Neon Nights Festival', category: 'music', venue: 'Expo Hall A', city: 'Lahore',
  starts_at: '2030-12-12T15:00:00Z', ends_at: '2030-12-12T21:00:00Z', image_url: '/images/events/music-1.svg', status: 'published',
  min_price_cents: 2500, currency: 'USD', remaining: 180, capacity: 400, ...over,
});

export const sampleBooking = (over: Partial<Booking> = {}): Booking => ({
  id: 5, reference: 'EF-7KQ2ZP', status: 'confirmed', payment_status: 'simulated_paid', event: sampleEvent(),
  items: [{ tier_id: 10, tier_name: 'General Admission', quantity: 2, unit_price_cents: 2500, subtotal_cents: 5000 }],
  subtotal_cents: 5000, fee_cents: 250, total_cents: 5250, currency: 'USD', ticket_token: 'tok_abc', checked_in_at: null,
  created_at: '2030-01-01T00:00:00Z', cancelled_at: null, ...over,
});
