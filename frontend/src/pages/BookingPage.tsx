import { useRef, useState } from 'react';
import { Link, useLocation, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { QRCodeCanvas } from 'qrcode.react';
import { CheckCircle2, CloudDownload, Download, Printer, XCircle } from 'lucide-react';
import { api, ApiError } from '@/lib/api';
import { useAuth } from '@/lib/auth';
import { useDocumentTitle } from '@/lib/hooks';
import { formatDateTimeTz, formatMoneyFull } from '@/lib/format';
import { Ticket, type TicketLine } from '@/components/Ticket';
import type { Booking } from '@/lib/types';
import { Button, buttonClasses } from '@/components/ui/Button';
import { ErrorState, Skeleton } from '@/components/ui/Feedback';
import { Modal } from '@/components/ui/Modal';
import { useToast } from '@/components/ui/Toast';
import { PaymentBadge, StatusBadge, canCancel } from '@/components/BookingBits';

function downloadTicketPng(b: Booking, qrCanvas: HTMLCanvasElement) {
  const w = 720, h = 960;
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  const ctx = c.getContext('2d'); if (!ctx) return;
  ctx.fillStyle = '#fdfbf7'; ctx.fillRect(0, 0, w, h);
  ctx.fillStyle = '#c2410c'; ctx.fillRect(0, 0, w, 14);
  ctx.fillStyle = '#1f1b16'; ctx.font = '600 34px "Instrument Sans", system-ui, sans-serif'; ctx.fillText('EventFlow ticket', 40, 80);
  ctx.font = '600 28px "Instrument Sans", system-ui, sans-serif'; ctx.fillText(b.event.title.slice(0, 40), 40, 140);
  ctx.fillStyle = '#5e554a'; ctx.font = '22px "Instrument Sans", system-ui, sans-serif';
  ctx.fillText(formatDateTimeTz(b.event.starts_at), 40, 185);
  ctx.fillText(`${b.event.venue} · ${b.event.city}`.slice(0, 55), 40, 220);
  ctx.fillText(b.items.map((i) => `${i.quantity} x ${i.tier_name}`).join(', ').slice(0, 55), 40, 255);
  ctx.drawImage(qrCanvas, 160, 300, 400, 400);
  ctx.fillStyle = '#1f1b16'; ctx.font = '500 36px "JetBrains Mono", ui-monospace, monospace'; ctx.textAlign = 'center';
  ctx.fillText(b.reference, w / 2, 770);
  ctx.fillStyle = '#7b7266'; ctx.font = '18px "Instrument Sans", system-ui, sans-serif';
  ctx.fillText('Demo project - payments are simulated', w / 2, 830);
  c.toBlob((blob) => {
    if (!blob) return;
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a'); a.href = url; a.download = `ticket-${b.reference}.png`; document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }, 'image/png');
}

export default function BookingPage() {
  const { reference = '' } = useParams();
  const loc = useLocation();
  const { user } = useAuth();
  const qc = useQueryClient();
  const { toast } = useToast();
  const stateBooking = (loc.state as { booking?: Booking } | null)?.booking;
  const [confirm, setConfirm] = useState(false);
  const qrWrap = useRef<HTMLDivElement>(null);
  useDocumentTitle(`Booking ${reference}`);

  const q = useQuery({ queryKey: ['booking', reference], queryFn: () => api.getBooking(reference), initialData: stateBooking?.reference === reference ? stateBooking : undefined, staleTime: stateBooking ? 10_000 : 0 });
  const cancel = useMutation({
    mutationFn: () => api.cancelBooking(reference),
    onSuccess: (b) => { qc.setQueryData(['booking', reference], b); void qc.invalidateQueries({ queryKey: ['my-bookings'] }); setConfirm(false); toast('Booking cancelled and the simulated payment refunded'); },
    onError: (e) => { setConfirm(false); toast(e instanceof ApiError ? e.message : 'Could not cancel the booking', 'error'); },
  });

  if (q.isPending) return <div className="container-page max-w-4xl py-10" aria-busy="true"><Skeleton className="h-10 w-1/2" /><Skeleton className="mt-6 h-96 w-full rounded-panel" /></div>;
  if (q.isError) return <div className="container-page max-w-3xl py-10"><ErrorState error={q.error} onRetry={() => q.refetch()} title={q.error instanceof ApiError && q.error.status === 404 ? 'Booking not found' : 'We couldn’t load this booking'} /></div>;
  const b = q.data;
  const active = b.status === 'confirmed';
  const token = b.ticket_token;

  const lines: TicketLine[] = [
    ...b.items.map((i) => ({ label: `${i.quantity} × ${i.tier_name}`, value: formatMoneyFull(i.subtotal_cents, b.currency) })),
    { label: 'Service fee (simulated)', value: formatMoneyFull(b.fee_cents, b.currency) },
    { label: 'Total', value: formatMoneyFull(b.total_cents, b.currency), strong: true },
    ...(b.checked_in_at ? [{ label: 'Checked in', value: formatDateTimeTz(b.checked_in_at) }] : []),
  ];

  return (
    <div className="container-page max-w-4xl py-10">
      <div className="no-print mb-6 flex items-start gap-3" role="status">
        {active ? <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-positive" strokeWidth={1.5} aria-hidden="true" /> : <XCircle className="mt-0.5 h-5 w-5 shrink-0 text-negative" strokeWidth={1.5} aria-hidden="true" />}
        <div><p className="text-body font-medium text-ink">{active ? 'Booking confirmed' : 'Booking cancelled'}</p>
          <p className="text-caption text-secondary">{active ? 'Show the QR code at the entrance' : 'This ticket is no longer valid'}</p></div>
      </div>

      <Ticket id="ticket-print" ariaLabel="Ticket" titleAs="h1" title={b.event.title} startsAt={b.event.starts_at} venue={b.event.venue} city={b.event.city}
        serial={b.reference} serialLabel="Booking reference" lines={lines}
        status={<><StatusBadge booking={b} /><PaymentBadge status={b.payment_status} /></>}
        stub={<div className="flex flex-col items-center gap-3" ref={qrWrap}>
          {token && active ? (
            <>
              <div className="rounded-control border border-hairline bg-paper p-2"><QRCodeCanvas value={token} size={160} level="M" marginSize={1} fgColor="#1f1b16" bgColor="#fdfbf7" role="img" aria-label={`QR code for booking ${b.reference}`} /></div>
              <p className="max-w-44 text-meta text-muted">Encodes an opaque ticket token only, no personal data</p>
            </>
          ) : (
            <p className="max-w-44 rounded-control bg-raised p-4 text-caption text-secondary">{active ? 'The QR code is only shown to the ticket owner' : 'QR code disabled for a cancelled booking'}</p>
          )}
        </div>} />
      <p className="mt-3 text-meta text-muted">Demo project. Payments are simulated and no money was charged</p>

      <div className="no-print mt-8 flex flex-wrap items-center gap-2">
        {token && active && <>
          <Button onClick={() => window.print()}><Printer className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />Print ticket</Button>
          <Button variant="secondary" onClick={() => { const c = qrWrap.current?.querySelector('canvas'); if (c) downloadTicketPng(b, c); }}><Download className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />Download ticket</Button>
          {b.ticket_url && <a href={b.ticket_url} target="_blank" rel="noopener noreferrer" className={buttonClasses('secondary')}
            title="Generated by an Azure Function and stored in private Blob Storage; the link expires after 15 minutes">
            <CloudDownload className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />E-ticket (cloud)</a>}
        </>}
        {canCancel(b, user?.role) && <Button variant="danger" onClick={() => setConfirm(true)}>Cancel booking</Button>}
        <Link to="/me/bookings" className="link ml-auto text-caption">All my bookings</Link>
      </div>

      <Modal open={confirm} onClose={() => !cancel.isPending && setConfirm(false)} title="Cancel this booking?"
        footer={<><Button variant="secondary" onClick={() => setConfirm(false)} disabled={cancel.isPending}>Keep booking</Button><Button variant="danger" loading={cancel.isPending} onClick={() => cancel.mutate()}>Yes, cancel booking</Button></>}>
        <p className="text-body text-secondary">Your tickets for <strong className="font-medium text-ink">{b.event.title}</strong> will be released and the simulated payment refunded. This cannot be undone.</p>
      </Modal>
    </div>
  );
}
