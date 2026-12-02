import { Link } from 'react-router-dom';
import type { EventSummary } from '@/lib/types';
import { availability, dateParts, eventImage, formatMoney } from '@/lib/format';
import { cn } from '@/lib/cn';
import { Perforation } from '@/components/Perforation';

/** Remaining seats as quiet mono text. Warning at 10% or fewer, negative when sold out. */
export function AvailabilityBadge({ remaining, capacity, className }: { remaining: number; capacity: number; className?: string }) {
  const a = availability(remaining, capacity);
  return (
    <span className={cn('font-mono text-meta', a.kind === 'sold_out' ? 'text-negative' : a.kind === 'almost' ? 'text-warning' : 'text-muted', className)}>
      {a.kind === 'sold_out' ? 'Sold out' : `${remaining} left`}
    </span>
  );
}

export function EventImage({ src, alt = '', className }: { src: string | null | undefined; alt?: string; className?: string }) {
  return (
    <img src={eventImage(src)} alt={alt} loading="lazy" decoding="async" className={className}
      onError={(e) => { const el = e.currentTarget; if (!el.src.endsWith('/fallback.svg')) el.src = '/images/events/fallback.svg'; }} />
  );
}

export function priceLabel(event: Pick<EventSummary, 'min_price_cents' | 'currency'>): string {
  return event.min_price_cents === null ? 'Pricing TBA' : event.min_price_cents === 0 ? 'Free' : `from ${formatMoney(event.min_price_cents, event.currency)}`;
}

export function EventCard({ event }: { event: EventSummary }) {
  const { month, day } = dateParts(event.starts_at);
  return (
    <article className="group relative flex flex-col rounded-card border border-hairline bg-paper shadow-card transition-colors hover:border-line hover:bg-raised">
      <div className="relative aspect-[16/9] overflow-hidden rounded-t-card bg-raised" aria-hidden="true">
        <EventImage src={event.image_url} className="h-full w-full object-cover" />
        <div className="absolute left-3 top-3 flex min-w-12 flex-col items-center rounded-control border border-hairline bg-paper px-2 pb-1 pt-1.5 text-center shadow-card">
          <span className="font-serif text-2xl leading-none text-ink tabular-nums">{day}</span>
          <span className="mt-0.5 text-meta text-secondary">{month}</span>
        </div>
      </div>
      <Perforation />
      <div className="flex flex-1 flex-col px-4 pb-4 pt-1">
        <h3 className="text-body font-medium text-ink">
          <Link to={`/events/${event.slug}`} className="rounded-tag after:absolute after:inset-0 after:rounded-card">{event.title}</Link>
        </h3>
        <p className="mt-1 truncate text-caption text-secondary">{event.venue} · {event.city}</p>
        <div className="mt-auto flex items-baseline justify-between gap-2 pt-3">
          <p className="text-body font-medium text-ink tabular-nums">{priceLabel(event)}</p>
          <AvailabilityBadge remaining={event.remaining} capacity={event.capacity} />
        </div>
      </div>
    </article>
  );
}

export function EventCardSkeleton() {
  return (
    <div className="card" aria-hidden="true">
      <div className="skeleton aspect-[16/9] rounded-b-none rounded-t-card" />
      <div className="space-y-3 px-4 pb-4 pt-6">
        <div className="skeleton h-5 w-4/5" />
        <div className="skeleton h-3 w-2/3" />
        <div className="skeleton h-4 w-1/2" />
      </div>
    </div>
  );
}
