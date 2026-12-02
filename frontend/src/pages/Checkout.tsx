import { useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, ShieldCheck } from 'lucide-react';
import { api, ApiError } from '@/lib/api';
import { useDocumentTitle } from '@/lib/hooks';
import { clearReservation, loadReservation } from '@/lib/checkoutState';
import { computeTotals, formatDateTimeTz, formatMoneyFull } from '@/lib/format';
import { Button } from '@/components/ui/Button';
import { EmptyState } from '@/components/ui/Feedback';
import { useToast } from '@/components/ui/Toast';
import { EventImage } from '@/components/events/EventCard';
import { Perforation } from '@/components/Perforation';
import { cn } from '@/lib/cn';

type Sim = 'success' | 'fail';
interface Problem { kind: 'sold_out' | 'payment' | 'network' | 'other'; message: string; tierName?: string; requestId?: string | null }

export default function Checkout() {
  useDocumentTitle('Checkout');
  const nav = useNavigate();
  const qc = useQueryClient();
  const { toast } = useToast();
  const [reservation] = useState(loadReservation);
  const [sim, setSim] = useState<Sim>('success');
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<Problem | null>(null);
  const attempt = useRef<{ sig: string; key: string } | null>(null);
  const inFlight = useRef(false);

  if (!reservation) {
    return <div className="container-page py-12"><EmptyState title="No reservation in progress" description="Pick an event and choose your tickets first"
      action={<Link to="/" className="link">Browse events</Link>} /></div>;
  }
  const totals = computeTotals(reservation.lines.map((l) => ({ tierId: l.tierId, unitPriceCents: l.unitPriceCents, quantity: l.quantity })));
  const body = { event_id: reservation.eventId, items: reservation.lines.map((l) => ({ tier_id: l.tierId, quantity: l.quantity })), simulate_payment: sim };

  const submit = async () => {
    if (inFlight.current) return; // guard against double submit
    inFlight.current = true; setBusy(true); setProblem(null);
    const sig = JSON.stringify(body);
    // One key per checkout attempt: kept across retries of the same submission, rotated if the request changed.
    if (!attempt.current || attempt.current.sig !== sig) attempt.current = { sig, key: crypto.randomUUID() };
    try {
      const booking = await api.createBooking(body, attempt.current.key);
      clearReservation();
      void qc.invalidateQueries({ queryKey: ['my-bookings'] });
      void qc.invalidateQueries({ queryKey: ['events'] });
      toast('Booking confirmed, your ticket is ready');
      nav(`/bookings/${booking.reference}`, { replace: true, state: { booking } });
    } catch (e) {
      if (e instanceof ApiError) {
        if (e.code === 'SOLD_OUT') {
          const tid = Number((e.details as { tier_id?: number }).tier_id);
          const tier = reservation.lines.find((l) => l.tierId === tid);
          setProblem({ kind: 'sold_out', message: e.message, tierName: tier?.tierName, requestId: e.requestId });
          attempt.current = null;
        } else if (e.code === 'PAYMENT_FAILED') {
          setProblem({ kind: 'payment', message: e.message, requestId: e.requestId });
          attempt.current = null; // definitive outcome: next click is a new attempt
        } else if (e.code === 'NETWORK_ERROR' || e.status >= 500) {
          setProblem({ kind: 'network', message: e.message, requestId: e.requestId }); // key kept for a safe retry
        } else {
          setProblem({ kind: 'other', message: e.message, requestId: e.requestId });
          attempt.current = null;
        }
      } else setProblem({ kind: 'other', message: 'Unexpected error' });
    } finally { inFlight.current = false; setBusy(false); }
  };

  return (
    <div className="container-page max-w-5xl py-10">
      <h1 className="font-serif text-title-sm font-normal text-ink sm:text-title">Checkout</h1>
      <div className="mt-8 grid gap-8 lg:grid-cols-[minmax(0,1fr)_368px]">
        <div className="space-y-6">
          {problem && (
            <div role="alert" className="rounded-card border border-negative/25 bg-negative-soft p-5">
              <p className="flex items-center gap-2 text-body font-medium text-ink"><AlertTriangle className="h-4 w-4 text-negative" strokeWidth={1.5} aria-hidden="true" />
                {problem.kind === 'sold_out' ? 'Tickets just sold out' : problem.kind === 'payment' ? 'Simulated payment failed' : problem.kind === 'network' ? 'Connection problem' : 'We could not complete your booking'}</p>
              <p className="mt-2 text-caption text-secondary">
                {problem.kind === 'sold_out' && (problem.tierName ? `Not enough "${problem.tierName}" tickets remain. ` : 'Not enough tickets remain for one of your tiers. ')}
                {problem.message}
                {problem.kind === 'payment' && ' No inventory was consumed and nothing was charged. Switch to "Simulate successful payment" and try again.'}
                {problem.kind === 'network' && ' Your request may have gone through; retrying is safe because we reuse the same idempotency key.'}
              </p>
              {problem.requestId && <p className="mt-2 font-mono text-meta text-muted">request id: {problem.requestId}</p>}
              {problem.kind === 'sold_out' && <Link to={`/events/${reservation.eventSlug}`} className="link mt-3 inline-block text-caption">Back to the event to adjust your tickets</Link>}
            </div>
          )}

          <section aria-labelledby="pay-h">
            <h2 id="pay-h" className="text-xl font-medium text-ink">Payment</h2>
            <p className="mt-3 flex items-start gap-2 rounded-card border border-hairline px-4 py-3 text-caption text-secondary">
              <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-muted" strokeWidth={1.5} aria-hidden="true" />
              <span>Simulated payment. No card is needed and no money is charged. Choose the outcome to simulate</span>
            </p>
            <fieldset className="mt-4 space-y-2" disabled={busy}>
              <legend className="sr-only">Simulated payment outcome</legend>
              {([['success', 'Simulate successful payment'], ['fail', 'Simulate failed payment']] as const).map(([v, label]) => (
                <label key={v} className={cn('flex h-12 cursor-pointer items-center gap-3 rounded-control border bg-paper px-4 text-body font-medium text-ink transition-colors hover:bg-raised', sim === v ? 'border-accent ring-1 ring-accent' : 'border-line')}>
                  <input type="radio" name="sim" value={v} checked={sim === v} onChange={() => setSim(v)} className="h-4 w-4 accent-accent" />{label}
                </label>
              ))}
            </fieldset>
          </section>
        </div>

        <aside className="lg:sticky lg:top-24 lg:self-start" aria-labelledby="sum-h">
          <div className="card">
            <div className="flex gap-4 p-5">
              <EventImage src={reservation.imageUrl} className="hidden h-14 w-20 shrink-0 rounded-control object-cover sm:block" />
              <div className="min-w-0">
                <h2 id="sum-h" className="text-body font-medium text-ink">{reservation.eventTitle}</h2>
                <p className="mt-1 text-caption text-secondary">{formatDateTimeTz(reservation.eventStartsAt)}</p>
                <p className="text-caption text-secondary">{reservation.venue} · {reservation.city}</p>
              </div>
            </div>
            <Perforation />
            <div className="p-5 pt-3">
              <ul className="space-y-2 text-body tabular-nums">
                {reservation.lines.map((l) => (
                  <li key={l.tierId} className="flex justify-between gap-3"><span className="text-ink">{l.quantity} × {l.tierName}</span><span className="text-ink">{formatMoneyFull(l.unitPriceCents * l.quantity, reservation.currency)}</span></li>
                ))}
              </ul>
              <div className="mt-4 space-y-2 border-t border-hairline pt-4 text-body tabular-nums">
                <div className="flex justify-between text-secondary"><span>Subtotal</span><span>{formatMoneyFull(totals.subtotal, reservation.currency)}</span></div>
                <div className="flex justify-between text-secondary"><span>Service fee (5%, simulated)</span><span>{formatMoneyFull(totals.fee, reservation.currency)}</span></div>
                <div className="flex justify-between pt-1 text-lg font-medium text-ink"><span>Total</span><span>{formatMoneyFull(totals.total, reservation.currency)}</span></div>
              </div>
              <Button className="mt-5 w-full" size="lg" loading={busy} onClick={submit}>{busy ? 'Processing…' : problem?.kind === 'network' ? 'Retry booking' : 'Confirm booking'}</Button>
              <Link to={`/events/${reservation.eventSlug}`} className="mt-4 block text-center text-caption text-secondary underline decoration-line transition-colors hover:text-ink">Change tickets</Link>
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}
