import { useMemo, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { CalendarClock, Info, MapPin, Minus, Plus, User as UserIcon } from 'lucide-react';
import { api, ApiError } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { useDocumentTitle } from '@/lib/hooks';
import { availability, computeTotals, formatDateLong, formatDateTimeTz, formatMoney, formatMoneyFull, formatTime, timeZoneName } from '@/lib/format';
import { saveReservation } from '@/lib/checkoutState';
import type { EventDetail as EventDetailT, TicketTier } from '@/lib/types';
import { Button } from '@/components/ui/Button';
import { Badge, EmptyState, ErrorState, Skeleton } from '@/components/ui/Feedback';
import { cn } from '@/lib/cn';
import { AvailabilityBadge, EventImage } from '@/components/events/EventCard';

export function maxFor(tier: TicketTier, others: number): number {
  return Math.max(0, Math.min(tier.max_per_order, tier.remaining, 10 - others));
}

function Stepper({ tier, value, max, onChange }: { tier: TicketTier; value: number; max: number; onChange: (n: number) => void }) {
  return (
    <div className="flex items-center gap-1" role="group" aria-label={`Quantity for ${tier.name}`}>
      <Button variant="secondary" size="sm" className="w-8 px-0" aria-label={`Decrease ${tier.name} quantity`} disabled={value <= 0} onClick={() => onChange(value - 1)}><Minus className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" /></Button>
      <output aria-live="polite" className="w-8 text-center font-mono text-body font-medium tabular-nums">{value}</output>
      <Button variant="secondary" size="sm" className="w-8 px-0" aria-label={`Increase ${tier.name} quantity`} disabled={value >= max} onClick={() => onChange(value + 1)}><Plus className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" /></Button>
    </div>
  );
}

const fact = 'flex gap-3';
const factIcon = 'mt-0.5 h-4 w-4 shrink-0 text-muted';

function Detail({ event }: { event: EventDetailT }) {
  const { user } = useAuth();
  const nav = useNavigate();
  const loc = useLocation();
  const [qty, setQty] = useState<Record<number, number>>({});
  const started = new Date(event.starts_at).getTime() <= Date.now();
  const bookable = event.status === 'published' && !started;
  const lines = event.tiers.filter((t) => (qty[t.id] ?? 0) > 0).map((t) => ({ tierId: t.id, unitPriceCents: t.price_cents, quantity: qty[t.id] }));
  const totals = useMemo(() => computeTotals(lines), [lines]);
  const count = lines.reduce((s, l) => s + l.quantity, 0);

  const reserve = () => {
    saveReservation({
      eventId: event.id, eventSlug: event.slug, eventTitle: event.title, eventStartsAt: event.starts_at, venue: event.venue, city: event.city,
      category: event.category, imageUrl: event.image_url, currency: event.currency,
      lines: event.tiers.filter((t) => (qty[t.id] ?? 0) > 0).map((t) => ({ tierId: t.id, tierName: t.name, unitPriceCents: t.price_cents, quantity: qty[t.id] })),
    });
    if (!user) nav(`/login?next=${encodeURIComponent('/checkout')}`, { state: { from: loc.pathname } });
    else nav('/checkout');
  };

  return (
    <article className="container-page py-8">
      <div className="relative h-56 w-full overflow-hidden rounded-panel bg-raised sm:h-72 lg:h-80">
        <EventImage src={event.image_url} alt={`Artwork for ${event.title}`} className="h-full w-full object-cover" />
      </div>
      <div className="grid gap-10 py-10 lg:grid-cols-[minmax(0,1fr)_384px] lg:gap-16">
        <div>
          <h1 className="font-serif text-display-sm font-normal text-ink sm:text-5xl sm:leading-[1.08]">{event.title}</h1>
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <Badge className="capitalize">{event.category}</Badge>
            {event.status !== 'published' && <Badge tone="warning" className="capitalize">{event.status}</Badge>}
            <AvailabilityBadge remaining={event.remaining} capacity={event.capacity} />
          </div>
          <dl className="mt-8 space-y-4 text-body text-ink">
            <div className={fact}><dt className="sr-only">Date and time</dt><CalendarClock className={factIcon} strokeWidth={1.5} aria-hidden="true" />
              <dd><time dateTime={event.starts_at}>{formatDateLong(event.starts_at)}</time><br />
                <span className="text-secondary">{formatTime(event.starts_at)} – {formatDateTimeTz(event.ends_at)}</span>
                <span className="block text-caption text-muted">Shown in your local time zone ({timeZoneName(new Date(event.starts_at))})</span></dd></div>
            <div className={fact}><dt className="sr-only">Venue</dt><MapPin className={factIcon} strokeWidth={1.5} aria-hidden="true" /><dd>{event.venue}, {event.city}</dd></div>
            <div className={fact}><dt className="sr-only">Organizer</dt><UserIcon className={factIcon} strokeWidth={1.5} aria-hidden="true" /><dd>Hosted by {event.organizer.name}</dd></div>
          </dl>
          <section className="mt-10 border-t border-hairline pt-8" aria-labelledby="about-h">
            <h2 id="about-h" className="text-xl font-medium text-ink">About this event</h2>
            <p className="mt-3 max-w-prose whitespace-pre-line text-body leading-7 text-secondary">{event.description}</p>
          </section>
        </div>

        <aside aria-labelledby="tickets-h" className="lg:sticky lg:top-24 lg:self-start">
          <div className="card p-6">
            <h2 id="tickets-h" className="text-xl font-medium text-ink">Tickets</h2>
            {event.tiers.length === 0 ? (
              <p className="mt-3 text-caption text-secondary">No ticket tiers have been set up yet</p>
            ) : (
              <ul className="mt-4 divide-y divide-hairline border-y border-hairline">
                {event.tiers.map((t) => {
                  const others = Object.entries(qty).reduce((s, [id, n]) => s + (Number(id) === t.id ? 0 : n), 0);
                  const max = maxFor(t, others);
                  const a = availability(t.remaining, t.capacity);
                  return (
                    <li key={t.id} className="flex items-center justify-between gap-3 py-4">
                      <div className="min-w-0">
                        <p className="text-body font-medium text-ink">{t.name}</p>
                        <p className="text-body text-secondary tabular-nums">{t.price_cents === 0 ? 'Free' : formatMoney(t.price_cents, event.currency)}</p>
                        <p className="mt-0.5 text-meta text-muted">
                          <span className={cn('font-mono', a.kind === 'almost' && 'text-warning', a.kind === 'sold_out' && 'text-negative')}>{a.kind === 'sold_out' ? 'Sold out' : `${t.remaining} left`}</span>
                          {a.kind !== 'sold_out' && <> · max {t.max_per_order} per order</>}
                        </p>
                      </div>
                      {t.remaining > 0 && bookable ? <Stepper tier={t} value={qty[t.id] ?? 0} max={max} onChange={(n) => setQty((q) => ({ ...q, [t.id]: n }))} /> : <Badge tone="negative">{t.remaining <= 0 ? 'Sold out' : 'Unavailable'}</Badge>}
                    </li>
                  );
                })}
              </ul>
            )}
            <p className="mt-2 text-meta text-muted">Up to 10 tickets per order</p>

            <div className="mt-5 space-y-2 text-body tabular-nums" aria-live="polite">
              <div className="flex justify-between text-secondary"><span>Subtotal ({count} {count === 1 ? 'ticket' : 'tickets'})</span><span>{formatMoneyFull(totals.subtotal, event.currency)}</span></div>
              <div className="flex justify-between text-secondary"><span>Service fee (5%, simulated)</span><span>{formatMoneyFull(totals.fee, event.currency)}</span></div>
              <div className="flex justify-between border-t border-hairline pt-3 font-medium text-ink"><span>Total</span><span>{formatMoneyFull(totals.total, event.currency)}</span></div>
            </div>
            <Button className="mt-5 w-full" size="lg" disabled={count === 0 || !bookable} onClick={reserve}>
              {!bookable ? (started ? 'Event has started' : 'Not available') : user ? 'Reserve tickets' : 'Sign in to reserve'}
            </Button>
            <p className="mt-4 flex items-start gap-2 text-meta text-muted"><Info className="mt-0.5 h-4 w-4 shrink-0" strokeWidth={1.5} aria-hidden="true" />Payment is simulated in this demo, so no card is needed and no money moves</p>
          </div>
        </aside>
      </div>
    </article>
  );
}

export default function EventDetailPage() {
  const { idOrSlug = '' } = useParams();
  const q = useQuery({ queryKey: ['event', idOrSlug], queryFn: () => api.getEvent(idOrSlug), retry: (n, e) => !(e instanceof ApiError && e.status === 404) && n < 2 });
  useDocumentTitle(q.data?.title ?? 'Event');
  if (q.isPending) return (
    <div aria-busy="true" className="container-page py-8"><Skeleton className="h-72 w-full rounded-panel" /><div className="space-y-4 py-10"><Skeleton className="h-10 w-2/3" /><Skeleton className="h-5 w-1/3" /><Skeleton className="h-32 w-full" /></div></div>
  );
  if (q.isError) {
    const notFound = q.error instanceof ApiError && q.error.status === 404;
    return <div className="container-page py-12">{notFound
      ? <EmptyState title="Event not found" description="It may have been removed or is not published yet" action={<Link to="/" className="link">Browse all events</Link>} />
      : <ErrorState error={q.error} onRetry={() => q.refetch()} title="We couldn't load this event" />}</div>;
  }
  return <Detail event={q.data} />;
}
