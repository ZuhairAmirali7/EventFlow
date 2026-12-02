import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CalendarPlus, Pencil } from 'lucide-react';
import { api, ApiError } from '@/lib/api';
import { useDocumentTitle } from '@/lib/hooks';
import { formatDateTime } from '@/lib/format';
import type { EventDetail } from '@/lib/types';
import { Button, LinkButton } from '@/components/ui/Button';
import { Badge, EmptyState, ErrorState, PageHeader, Skeleton } from '@/components/ui/Feedback';
import { DataTable } from '@/components/ui/Table';
import { Pagination } from '@/components/ui/Pagination';
import { useToast } from '@/components/ui/Toast';

export default function OrganizerEvents() {
  useDocumentTitle('Your events');
  const [page, setPage] = useState(1);
  const qc = useQueryClient();
  const { toast } = useToast();
  const q = useQuery({ queryKey: ['org-events', page], queryFn: () => api.orgEvents({ page, page_size: 20 }) });
  const toggle = useMutation({
    mutationFn: (e: EventDetail) => (e.status === 'published' ? api.unpublishEvent(e.id) : api.publishEvent(e.id)),
    onSuccess: (e) => { toast(e.status === 'published' ? `“${e.title}” is now published` : `“${e.title}” moved back to draft`); void qc.invalidateQueries({ queryKey: ['org-events'] }); void qc.invalidateQueries({ queryKey: ['events'] }); },
    onError: (e) => toast(e instanceof ApiError ? e.message : 'Action failed', 'error'),
  });
  const tone = { published: 'positive', draft: 'neutral', cancelled: 'negative' } as const;

  return (
    <div>
      <PageHeader title="Events" description="Create, edit and publish your events" actions={<LinkButton to="/organizer/events/new"><CalendarPlus className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />New event</LinkButton>} />
      {q.isPending ? <div className="space-y-2" aria-busy="true">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-11 rounded-control" />)}</div>
        : q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} />
        : q.data.items.length === 0 ? <EmptyState title="No events yet" description="Create your first event, add ticket tiers, then publish it so it shows on Discover" action={<LinkButton to="/organizer/events/new">Create event</LinkButton>} />
        : <>
          <DataTable caption="Your events" rows={q.data.items} rowKey={(e) => e.id} columns={[
            { key: 'title', header: 'Event', cell: (e) => <div><Link className="font-medium text-ink transition-colors hover:text-accent" to={`/organizer/events/${e.id}/edit`}>{e.title}</Link><p className="text-meta text-muted">{e.venue} · {e.city}</p></div> },
            { key: 'date', header: 'Starts', cell: (e) => formatDateTime(e.starts_at), className: 'font-mono text-caption' },
            { key: 'status', header: 'Status', cell: (e) => <Badge tone={tone[e.status]} className="capitalize">{e.status}</Badge> },
            { key: 'sold', header: 'Sold', cell: (e) => `${e.capacity - e.remaining} / ${e.capacity}`, className: 'font-mono text-caption tabular-nums' },
            { key: 'actions', header: 'Actions', cell: (e) => (
              <div className="flex flex-wrap justify-end gap-2 md:justify-start">
                <LinkButton to={`/organizer/events/${e.id}/edit`} variant="secondary" size="sm"><Pencil className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />Edit</LinkButton>
                {e.status !== 'cancelled' && <Button size="sm" variant={e.status === 'published' ? 'ghost' : 'secondary'} loading={toggle.isPending && toggle.variables?.id === e.id} onClick={() => toggle.mutate(e)}>{e.status === 'published' ? 'Unpublish' : 'Publish'}</Button>}
              </div>) },
          ]} />
          <Pagination page={q.data.page} pageSize={q.data.page_size} total={q.data.total} onChange={setPage} />
        </>}
    </div>
  );
}
