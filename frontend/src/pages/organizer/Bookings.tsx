import { useState } from 'react';
import { useMutation, useQuery, useQueryClient, keepPreviousData } from '@tanstack/react-query';
import { Download, Search } from 'lucide-react';
import { api, ApiError, downloadCsv } from '@/lib/api';
import { useDebounced, useDocumentTitle } from '@/lib/hooks';
import { formatDateTimeTz, formatMoneyFull } from '@/lib/format';
import type { Booking } from '@/lib/types';
import { Button } from '@/components/ui/Button';
import { Input, Select } from '@/components/ui/Form';
import { EmptyState, ErrorState, PageHeader, Skeleton } from '@/components/ui/Feedback';
import { DataTable } from '@/components/ui/Table';
import { Modal } from '@/components/ui/Modal';
import { Pagination } from '@/components/ui/Pagination';
import { useToast } from '@/components/ui/Toast';
import { PaymentBadge, StatusBadge } from '@/components/BookingBits';

export default function OrganizerBookings() {
  useDocumentTitle('Bookings');
  const qc = useQueryClient();
  const { toast } = useToast();
  const [q, setQ] = useState('');
  const [eventId, setEventId] = useState('');
  const [status, setStatus] = useState('');
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<Booking | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [exporting, setExporting] = useState(false);
  const dq = useDebounced(q.trim(), 300);
  const filters = { q: dq || undefined, event_id: eventId || undefined, status: status || undefined };

  const events = useQuery({ queryKey: ['org-events', 'all'], queryFn: () => api.orgEvents({ page: 1, page_size: 100 }), staleTime: 60_000 });
  const list = useQuery({ queryKey: ['org-bookings', filters, page], queryFn: () => api.orgBookings({ ...filters, page, page_size: 20 }), placeholderData: keepPreviousData });

  const cancel = useMutation({
    mutationFn: (ref: string) => api.cancelBooking(ref),
    onSuccess: (b) => { toast(`Booking ${b.reference} cancelled and refunded (simulated)`); setSelected({ ...b, attendee: selected?.attendee ?? b.attendee }); setConfirm(false); void qc.invalidateQueries({ queryKey: ['org-bookings'] }); void qc.invalidateQueries({ queryKey: ['org-dashboard'] }); },
    onError: (e) => { setConfirm(false); toast(e instanceof ApiError ? e.message : 'Cancel failed', 'error'); },
  });

  const exportCsv = async () => {
    setExporting(true);
    try { await downloadCsv(filters); toast('CSV export downloaded'); }
    catch (e) { toast(e instanceof ApiError ? e.message : 'Export failed', 'error'); }
    finally { setExporting(false); }
  };
  const reset = (fn: () => void) => { fn(); setPage(1); };

  return (
    <div>
      <PageHeader title="Bookings" description="Search, review and manage bookings across your events"
        actions={<Button variant="secondary" onClick={exportCsv} loading={exporting}><Download className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />Export CSV</Button>} />
      <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-[1fr_16rem_12rem]">
        <div className="relative"><Search className="pointer-events-none absolute left-3 top-9 h-4 w-4 text-muted" strokeWidth={1.5} aria-hidden="true" />
          <Input label="Search" type="search" placeholder="Reference, name or email" className="pl-9" value={q} onChange={(e) => reset(() => setQ(e.target.value))} /></div>
        <Select label="Event" value={eventId} onChange={(e) => reset(() => setEventId(e.target.value))}>
          <option value="">All events</option>{events.data?.items.map((e) => <option key={e.id} value={e.id}>{e.title}</option>)}
        </Select>
        <Select label="Status" value={status} onChange={(e) => reset(() => setStatus(e.target.value))}>
          <option value="">Any status</option><option value="confirmed">Confirmed</option><option value="cancelled">Cancelled</option>
        </Select>
      </div>

      {list.isPending ? <div className="space-y-2" aria-busy="true">{[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-11 rounded-control" />)}</div>
        : list.isError ? <ErrorState error={list.error} onRetry={() => list.refetch()} />
        : list.data.items.length === 0 ? <EmptyState title="No bookings found" description="Try a different reference or email, or set the filters back to all events and any status" />
        : <>
          <DataTable caption="Bookings" rows={list.data.items} rowKey={(b) => b.id} onRowClick={setSelected} columns={[
            { key: 'ref', header: 'Reference', cell: (b) => <button type="button" onClick={(e) => { e.stopPropagation(); setSelected(b); }} className="rounded-tag font-mono text-caption font-medium text-ink underline decoration-line underline-offset-3 transition-colors hover:text-accent hover:decoration-accent">{b.reference}</button> },
            { key: 'attendee', header: 'Attendee', cell: (b) => <div><p>{b.attendee?.name ?? '—'}</p><p className="text-meta text-muted">{b.attendee?.email}</p></div> },
            { key: 'event', header: 'Event', cell: (b) => b.event.title },
            { key: 'qty', header: 'Tickets', cell: (b) => b.items.reduce((s, i) => s + i.quantity, 0), className: 'font-mono text-caption tabular-nums' },
            { key: 'total', header: 'Total', cell: (b) => formatMoneyFull(b.total_cents, b.currency), className: 'font-mono text-caption tabular-nums' },
            { key: 'status', header: 'Status', cell: (b) => <StatusBadge booking={b} /> },
          ]} />
          <Pagination page={list.data.page} pageSize={list.data.page_size} total={list.data.total} onChange={setPage} />
        </>}

      <Modal side open={!!selected} onClose={() => { if (!cancel.isPending) { setSelected(null); setConfirm(false); } }} title={selected ? `Booking ${selected.reference}` : 'Booking'}
        footer={selected && selected.status === 'confirmed' && !selected.checked_in_at ? (confirm
          ? <><Button variant="secondary" onClick={() => setConfirm(false)} disabled={cancel.isPending}>Keep booking</Button><Button variant="danger" loading={cancel.isPending} onClick={() => cancel.mutate(selected.reference)}>Confirm cancel &amp; refund</Button></>
          : <Button variant="danger" onClick={() => setConfirm(true)}>Cancel &amp; refund (simulated)</Button>) : undefined}>
        {selected && (
          <div className="space-y-5 text-body">
            {confirm && <p role="alert" className="rounded-control border border-negative/25 bg-negative-soft p-3 text-ink">Cancel this booking? Inventory is restored and the simulated payment refunded. This cannot be undone.</p>}
            <div className="flex flex-wrap gap-2"><StatusBadge booking={selected} /><PaymentBadge status={selected.payment_status} /></div>
            <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2">
              <dt className="text-muted">Event</dt><dd>{selected.event.title}</dd>
              <dt className="text-muted">Starts</dt><dd>{formatDateTimeTz(selected.event.starts_at)}</dd>
              <dt className="text-muted">Attendee</dt><dd>{selected.attendee?.name} <span className="text-muted">({selected.attendee?.email})</span></dd>
              <dt className="text-muted">Booked</dt><dd>{formatDateTimeTz(selected.created_at)}</dd>
              {selected.checked_in_at && <><dt className="text-muted">Checked in</dt><dd>{formatDateTimeTz(selected.checked_in_at)}</dd></>}
              {selected.cancelled_at && <><dt className="text-muted">Cancelled</dt><dd>{formatDateTimeTz(selected.cancelled_at)}</dd></>}
            </dl>
            <ul className="divide-y divide-hairline border-y border-hairline">
              {selected.items.map((i) => <li key={i.tier_id} className="flex justify-between py-2"><span>{i.quantity} × {i.tier_name}</span><span>{formatMoneyFull(i.subtotal_cents, selected.currency)}</span></li>)}
            </ul>
            <div className="space-y-1 tabular-nums">
              <div className="flex justify-between"><span>Subtotal</span><span>{formatMoneyFull(selected.subtotal_cents, selected.currency)}</span></div>
              <div className="flex justify-between"><span>Service fee (simulated)</span><span>{formatMoneyFull(selected.fee_cents, selected.currency)}</span></div>
              <div className="flex justify-between font-medium text-ink"><span>Total</span><span>{formatMoneyFull(selected.total_cents, selected.currency)}</span></div>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
