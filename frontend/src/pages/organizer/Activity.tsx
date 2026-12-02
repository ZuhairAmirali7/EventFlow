import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '@/lib/api';
import { useDocumentTitle } from '@/lib/hooks';
import { formatDateTimeTz } from '@/lib/format';
import { Badge, EmptyState, ErrorState, PageHeader, Skeleton } from '@/components/ui/Feedback';
import { Pagination } from '@/components/ui/Pagination';

export default function ActivityPage() {
  useDocumentTitle('Activity');
  const [page, setPage] = useState(1);
  const q = useQuery({ queryKey: ['org-activity', page], queryFn: () => api.activity({ page, page_size: 25 }) });
  return (
    <div>
      <PageHeader title="Activity" description="A history of meaningful actions on your events" />
      {q.isPending ? <div className="space-y-2" aria-busy="true">{[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-11 rounded-control" />)}</div>
        : q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} />
        : q.data.items.length === 0 ? <EmptyState title="No activity yet" description="Bookings, check-ins and event changes will appear here once your first event is published" />
        : <>
          <ul className="card divide-y divide-hairline">
            {q.data.items.map((a) => (
              <li key={a.id} className="flex min-h-11 flex-col gap-1 px-4 py-3 transition-colors hover:bg-raised sm:flex-row sm:items-center sm:justify-between">
                <div><p className="text-body text-ink">{a.summary}</p>
                  <p className="mt-0.5 font-mono text-meta text-muted">{a.entity_type} {a.entity_id}{a.actor_role && <> · {a.actor_role}</>}</p></div>
                <div className="flex items-center gap-3"><Badge>{a.action}</Badge><time dateTime={a.created_at} className="font-mono text-meta text-muted">{formatDateTimeTz(a.created_at)}</time></div>
              </li>))}
          </ul>
          <Pagination page={q.data.page} pageSize={q.data.page_size} total={q.data.total} onChange={setPage} />
        </>}
    </div>
  );
}
