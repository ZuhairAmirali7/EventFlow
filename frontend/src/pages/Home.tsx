import { useEffect, useState, type FormEvent } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useQuery, keepPreviousData } from '@tanstack/react-query';
import { ArrowRight, Search, SearchX, X } from 'lucide-react';
import { api } from '@/lib/api';
import { useDocumentTitle } from '@/lib/hooks';
import { cn } from '@/lib/cn';
import { Button } from '@/components/ui/Button';
import { Input, Select } from '@/components/ui/Form';
import { EmptyState, ErrorState } from '@/components/ui/Feedback';
import { Pagination } from '@/components/ui/Pagination';
import { AvailabilityBadge, EventCard, EventCardSkeleton, priceLabel } from '@/components/events/EventCard';
import { Ticket, TicketSkeleton } from '@/components/Ticket';
import type { EventFilters, EventSummary } from '@/lib/types';

const PAGE_SIZE = 12;

const chip = 'inline-flex h-9 items-center rounded-control border px-3 text-body font-medium transition-colors';

/** The next upcoming published event, set as a paper ticket. Hidden when there is none. */
function HeroTicket() {
  const q = useQuery({
    queryKey: ['events', 'hero-next'],
    queryFn: () => api.listEvents({ upcoming: true, sort: 'date', page: 1, page_size: 1 }),
    staleTime: 60_000,
  });
  if (q.isPending) return <div aria-busy="true" aria-label="Loading the next event"><TicketSkeleton /></div>;
  const e: EventSummary | undefined = q.data?.items[0];
  if (!e) return null;
  return (
    <Ticket
      size="lg" ariaLabel={`Next event: ${e.title}`}
      title={e.title} titleAs="h2" startsAt={e.starts_at} venue={e.venue} city={e.city}
      href={`/events/${e.slug}`}
      stub={<>
        <p className="text-meta text-muted">Next on</p>
        <p className="text-2xl font-medium text-ink tabular-nums">{priceLabel(e)}</p>
        <AvailabilityBadge remaining={e.remaining} capacity={e.capacity} />
        <span className="mt-2 inline-flex items-center gap-1 text-caption font-medium text-accent">View event<ArrowRight className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" /></span>
      </>}
    />
  );
}

export default function Home() {
  useDocumentTitle('Discover events');
  const [params, setParams] = useSearchParams();
  const q = params.get('q') ?? '';
  const category = params.get('category') ?? '';
  const dateFrom = params.get('date_from') ?? '';
  const dateTo = params.get('date_to') ?? '';
  const sort = (params.get('sort') as 'date' | 'price' | null) ?? 'date';
  const page = Math.max(1, Number(params.get('page') ?? 1) || 1);
  const [search, setSearch] = useState(q);
  useEffect(() => setSearch(q), [q]);

  const update = (patch: Record<string, string | null>, resetPage = true) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(patch)) { if (v) next.set(k, v); else next.delete(k); }
    if (resetPage) next.delete('page');
    setParams(next, { replace: false });
  };

  const filters: EventFilters = { q: q || undefined, category: category || undefined, date_from: dateFrom || undefined, date_to: dateTo || undefined, sort, page, page_size: PAGE_SIZE };
  const events = useQuery({ queryKey: ['events', filters], queryFn: () => api.listEvents(filters), placeholderData: keepPreviousData });
  const cats = useQuery({ queryKey: ['categories'], queryFn: api.categories, staleTime: 60_000 });

  const dateInvalid = !!dateFrom && !!dateTo && dateTo < dateFrom;
  const hasFilters = !!(q || category || dateFrom || dateTo);
  const onSubmit = (e: FormEvent) => { e.preventDefault(); update({ q: search.trim() || null }); };

  return (
    <>
      <section className="border-b border-hairline">
        <div className="container-page grid items-center gap-12 py-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)] lg:gap-16 lg:py-20">
          <div>
            <h1 className="max-w-2xl font-serif text-display-sm font-normal text-ink sm:text-6xl sm:leading-[1.04] sm:tracking-tight lg:text-display">Tickets for what’s on in Lahore, Karachi and Islamabad</h1>
            <p className="mt-5 max-w-xl text-lg text-secondary">See live seat counts on every event and get a QR ticket the moment you book</p>
            <form role="search" onSubmit={onSubmit} className="mt-8 flex max-w-xl flex-col gap-2 sm:flex-row">
              <div className="relative flex-1">
                <Search className="pointer-events-none absolute left-3 inset-y-0 my-auto h-4 w-4 text-muted" strokeWidth={1.5} aria-hidden="true" />
                <Input label="Search events" hideLabel type="search" value={search} onChange={(e) => setSearch(e.target.value)}
                  placeholder="Title, venue or city" className="h-12 pl-10" />
              </div>
              <Button type="submit" size="lg">Search</Button>
            </form>
          </div>
          <HeroTicket />
        </div>
      </section>

      <div className="container-page py-10">
        <div className="mb-6 flex flex-wrap gap-2" role="group" aria-label="Filter by category">
          <button type="button" aria-pressed={!category} onClick={() => update({ category: null })}
            className={cn(chip, !category ? 'border-accent/30 bg-accent-soft text-ink' : 'border-line bg-paper text-secondary hover:bg-raised hover:text-ink')}>
            All
          </button>
          {cats.data?.map((c) => (
            <button key={c.category} type="button" aria-pressed={category === c.category} onClick={() => update({ category: category === c.category ? null : c.category })}
              className={cn(chip, 'capitalize', category === c.category ? 'border-accent/30 bg-accent-soft text-ink' : 'border-line bg-paper text-secondary hover:bg-raised hover:text-ink')}>
              {c.category}<span className="ml-2 font-mono text-meta text-muted"><span className="sr-only"> </span>{c.count}</span>
            </button>
          ))}
        </div>

        <div className="mb-10 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-[1fr_1fr_1fr_auto] lg:items-end">
          <Input label="From date" type="date" value={dateFrom} onChange={(e) => update({ date_from: e.target.value || null })} />
          <Input label="To date" type="date" value={dateTo} min={dateFrom || undefined} onChange={(e) => update({ date_to: e.target.value || null })}
            error={dateInvalid ? 'End date must be after the start date' : undefined} />
          <Select label="Sort by" value={sort} onChange={(e) => update({ sort: e.target.value === 'date' ? null : e.target.value })}>
            <option value="date">Date (soonest)</option>
            <option value="price">Price (lowest)</option>
          </Select>
          <div className="min-h-10">
            {hasFilters && <Button variant="ghost" onClick={() => setParams(new URLSearchParams())}><X className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />Clear filters</Button>}
          </div>
        </div>

        <div aria-live="polite" className="sr-only">{events.data ? `${events.data.total} events found` : ''}</div>

        {events.isError ? (
          <ErrorState error={events.error} onRetry={() => events.refetch()} title="We couldn’t load events" />
        ) : events.isPending ? (
          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4" aria-busy="true" aria-label="Loading events">
            {Array.from({ length: 8 }, (_, i) => <EventCardSkeleton key={i} />)}
          </div>
        ) : events.data.items.length === 0 ? (
          <EmptyState icon={<SearchX className="h-5 w-5" strokeWidth={1.5} aria-hidden="true" />} title="No events match your search"
            description="Try a different keyword, widen the dates or clear the filters"
            action={hasFilters ? <Button variant="secondary" onClick={() => setParams(new URLSearchParams())}>Clear filters</Button> : undefined} />
        ) : (
          <>
            <div className="mb-4 flex items-baseline justify-between">
              <h2 className="text-xl font-medium text-ink">What’s on</h2>
              <p className="font-mono text-meta text-muted">{events.data.total} {events.data.total === 1 ? 'event' : 'events'}</p>
            </div>
            <div className={cn('grid gap-6 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4', events.isPlaceholderData && 'opacity-60 transition-opacity')}>
              {events.data.items.map((e) => <EventCard key={e.id} event={e} />)}
            </div>
            <Pagination page={events.data.page} pageSize={events.data.page_size} total={events.data.total}
              onChange={(p) => { update({ page: p > 1 ? String(p) : null }, false); window.scrollTo({ top: 0 }); }} />
          </>
        )}
      </div>
    </>
  );
}
