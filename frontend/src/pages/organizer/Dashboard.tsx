import { lazy, Suspense, useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '@/lib/api';
import { useDocumentTitle } from '@/lib/hooks';
import { formatDateTime, formatMoneyFull } from '@/lib/format';
import { Card, ErrorState, PageHeader, ProgressBar, Skeleton } from '@/components/ui/Feedback';
import { LinkButton } from '@/components/ui/Button';
import { cn } from '@/lib/cn';
import type { Dashboard as D } from '@/lib/types';
import type { Metric } from '@/components/TrendChart';

const TrendChart = lazy(() => import('@/components/TrendChart'));

function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <Card className="min-w-0 p-4 sm:p-5">
      <p className="text-caption text-secondary">{label}</p>
      <p className="mt-3 text-2xl font-medium tabular-nums text-ink sm:text-stat">{value}</p>
      {hint && <p className="mt-2 text-meta text-muted">{hint}</p>}
    </Card>
  );
}

const seg = (on: boolean) => cn('h-7 rounded-tag px-3 text-caption font-medium transition-colors', on ? 'bg-raised text-ink' : 'text-secondary hover:text-ink');

export function trendSummary(trend: D['trend'], days: number): string {
  if (trend.length === 0) return `No bookings in the last ${days} days.`;
  const b = trend.reduce((s, t) => s + t.bookings, 0), tk = trend.reduce((s, t) => s + t.tickets, 0), r = trend.reduce((s, t) => s + t.revenue_cents, 0);
  const peak = trend.reduce((m, t) => (t.bookings > m.bookings ? t : m), trend[0]);
  return `Over the last ${days} days there were ${b} bookings covering ${tk} tickets and ${formatMoneyFull(r)} of simulated revenue. The busiest day was ${peak.date} with ${peak.bookings} bookings.`;
}

export default function Dashboard() {
  useDocumentTitle('Organizer overview');
  const [days, setDays] = useState<7 | 30 | 90>(30);
  const [metric, setMetric] = useState<Metric>('bookings');
  const q = useQuery({ queryKey: ['org-dashboard', days], queryFn: () => api.dashboard(days), refetchInterval: 60_000 });
  const d = q.data;

  return (
    <div>
      <PageHeader title="Overview" description="Live figures from your events" actions={<LinkButton to="/organizer/events/new" size="md">New event</LinkButton>} />
      {q.isError && !d ? <ErrorState error={q.error} onRetry={() => q.refetch()} title="Couldn’t load the dashboard" /> : (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4" aria-busy={q.isPending}>
            {q.isPending || !d ? Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-28 rounded-card" />) : <>
              <Stat label="Simulated revenue" value={formatMoneyFull(d.totals.revenue_cents)} hint="No real money moved" />
              <Stat label="Tickets sold" value={d.totals.tickets_sold.toLocaleString()} hint={`${d.totals.sell_through_pct.toFixed(1)}% of capacity`} />
              <Stat label="Bookings" value={d.totals.bookings.toLocaleString()} />
              <Stat label="Checked in" value={d.totals.checked_in.toLocaleString()} />
            </>}
          </div>

          <div className="mt-6 grid gap-6 lg:grid-cols-3">
            <Card className="p-6 lg:col-span-2">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="text-body font-medium text-ink">{metric === 'bookings' ? 'Bookings per day' : 'Simulated revenue per day'}</h2>
                <div className="flex flex-wrap gap-2">
                  <div role="group" aria-label="Metric" className="flex rounded-control border border-line p-0.5">
                    {(['bookings', 'revenue'] as const).map((m) => (
                      <button key={m} type="button" aria-pressed={metric === m} onClick={() => setMetric(m)} className={seg(metric === m)}>{m === 'bookings' ? 'Bookings' : 'Revenue'}</button>))}
                  </div>
                  <div role="group" aria-label="Time range" className="flex rounded-control border border-line p-0.5">
                    {([7, 30, 90] as const).map((n) => (
                      <button key={n} type="button" aria-pressed={days === n} onClick={() => setDays(n)} className={cn(seg(days === n), 'font-mono')}>{n}d</button>))}
                  </div>
                </div>
              </div>
              {d ? (
                <>
                  <p className="mt-2 text-caption text-secondary" data-testid="trend-summary">{trendSummary(d.trend, days)}</p>
                  <div className="mt-4"><Suspense fallback={<Skeleton className="h-[300px] w-full" />}><TrendChart trend={d.trend} metric={metric} /></Suspense></div>
                  <div className="sr-only"><table><caption>Daily bookings and simulated revenue for the last {days} days</caption>
                    <thead><tr><th scope="col">Date</th><th scope="col">Bookings</th><th scope="col">Tickets</th><th scope="col">Simulated revenue</th></tr></thead>
                    <tbody>{d.trend.map((t) => <tr key={t.date}><th scope="row">{t.date}</th><td>{t.bookings}</td><td>{t.tickets}</td><td>{formatMoneyFull(t.revenue_cents)}</td></tr>)}</tbody></table></div>
                </>
              ) : <Skeleton className="mt-4 h-[300px] w-full" />}
            </Card>

            <Card className="p-6">
              <h2 className="text-body font-medium text-ink">Upcoming events</h2>
              {d && <p className="mt-1 text-meta text-muted">{d.totals.published} of {d.totals.events} events published</p>}
              {!d ? <Skeleton className="mt-4 h-40" /> : d.upcoming.length === 0 ? <p className="mt-4 text-caption text-secondary">No upcoming events. Publish an event to start selling tickets</p> : (
                <ul className="mt-5 space-y-5">{d.upcoming.map((e) => {
                  const pct = e.capacity ? Math.round((e.sold / e.capacity) * 100) : 0;
                  return (<li key={e.id}>
                    <div className="flex items-baseline justify-between gap-3"><Link to={`/organizer/events/${e.id}/edit`} className="truncate text-body font-medium text-ink transition-colors hover:text-accent">{e.title}</Link><span className="shrink-0 font-mono text-meta text-secondary tabular-nums">{e.sold}/{e.capacity}</span></div>
                    <p className="mb-2 mt-0.5 font-mono text-meta text-muted">{formatDateTime(e.starts_at)} · {pct}% sold</p>
                    <ProgressBar value={e.sold} max={e.capacity} label={`${e.title} sell-through`} /></li>);
                })}</ul>)}
            </Card>
          </div>

          <section className="mt-10" aria-labelledby="recent-h">
            <div className="flex items-baseline justify-between"><h2 id="recent-h" className="text-body font-medium text-ink">Recent activity</h2><Link to="/organizer/activity" className="link text-caption">View all</Link></div>
            {!d ? <Skeleton className="mt-3 h-32" /> : d.recent_activity.length === 0 ? <p className="mt-3 text-caption text-secondary">Bookings, check-ins and event changes will appear here</p> : (
              <ul className="mt-3 divide-y divide-hairline border-y border-hairline">{d.recent_activity.map((a) => (
                <li key={a.id} className="flex flex-col gap-1 py-3 sm:flex-row sm:items-center sm:justify-between"><p className="text-body text-ink">{a.summary}</p><p className="shrink-0 font-mono text-meta text-muted">{formatDateTime(a.created_at)} · {a.action}</p></li>))}</ul>)}
          </section>
        </>
      )}
    </div>
  );
}
