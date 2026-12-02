import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ArrowRight, Ticket } from 'lucide-react';
import { api } from '@/lib/api';
import { useDocumentTitle } from '@/lib/hooks';
import { formatDateTime, formatMoneyFull } from '@/lib/format';
import { LinkButton } from '@/components/ui/Button';
import { EmptyState, ErrorState, PageHeader, Skeleton } from '@/components/ui/Feedback';
import { Pagination } from '@/components/ui/Pagination';
import { Tabs } from '@/components/ui/Tabs';
import { StatusBadge } from '@/components/BookingBits';
import { EventImage } from '@/components/events/EventCard';

export default function MyBookings() {
  useDocumentTitle('My bookings');
  const [tab, setTab] = useState('upcoming');
  const [page, setPage] = useState(1);
  const q = useQuery({ queryKey: ['my-bookings', page], queryFn: () => api.myBookings({ page, page_size: 20 }) });
  const now = Date.now();
  const items = q.data?.items ?? [];
  const upcoming = items.filter((b) => b.status === 'confirmed' && new Date(b.event.ends_at).getTime() >= now);
  const past = items.filter((b) => !(b.status === 'confirmed' && new Date(b.event.ends_at).getTime() >= now));
  const shown = tab === 'upcoming' ? upcoming : past;

  return (
    <div className="container-page max-w-4xl py-10">
      <PageHeader title="My bookings" description="Your tickets and order history" />
      <Tabs label="Booking filter" value={tab} onChange={setTab} tabs={[{ id: 'upcoming', label: 'Upcoming', count: q.data ? upcoming.length : undefined }, { id: 'past', label: 'Past and cancelled', count: q.data ? past.length : undefined }]} />
      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`} className="mt-6">
        {q.isPending ? <div className="space-y-3" aria-busy="true">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-28 w-full rounded-card" />)}</div>
          : q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} />
          : shown.length === 0 ? <EmptyState icon={<Ticket className="h-5 w-5" strokeWidth={1.5} aria-hidden="true" />} title={tab === 'upcoming' ? 'No upcoming bookings' : 'No past or cancelled bookings'} description="Pick an event on Discover, reserve seats and your ticket will appear here" action={<LinkButton to="/">Discover events</LinkButton>} />
          : <ul className="space-y-3">{shown.map((b) => (
            <li key={b.id} className="group relative flex gap-4 rounded-card border border-hairline bg-paper p-3 shadow-card transition-colors hover:border-line hover:bg-raised sm:p-4">
              <EventImage src={b.event.image_url} className="hidden h-24 w-36 shrink-0 rounded-control object-cover sm:block" />
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2"><StatusBadge booking={b} /><span className="font-mono text-meta text-muted">{b.reference}</span></div>
                <h2 className="mt-2 truncate text-body font-medium text-ink"><Link className="after:absolute after:inset-0 after:rounded-card" to={`/bookings/${b.reference}`}>{b.event.title}</Link></h2>
                <p className="text-caption text-secondary">{formatDateTime(b.event.starts_at)} · {b.event.venue}</p>
                <p className="mt-1 text-caption text-secondary tabular-nums">{(() => { const n = b.items.reduce((s, i) => s + i.quantity, 0); return `${n} ${n === 1 ? 'ticket' : 'tickets'}`; })()} · {formatMoneyFull(b.total_cents, b.currency)}</p>
              </div>
              <ArrowRight className="h-4 w-4 shrink-0 self-center text-muted" strokeWidth={1.5} aria-hidden="true" />
            </li>))}</ul>}
        {q.data && <Pagination page={q.data.page} pageSize={q.data.page_size} total={q.data.total} onChange={setPage} />}
      </div>
    </div>
  );
}
