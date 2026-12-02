import { CheckCircle2 } from 'lucide-react';
import type { Booking } from '@/lib/types';
import { Badge } from '@/components/ui/Feedback';

export function StatusBadge({ booking }: { booking: Pick<Booking, 'status' | 'checked_in_at' | 'payment_status'> }) {
  if (booking.status === 'cancelled') return <Badge tone="negative">Cancelled</Badge>;
  if (booking.checked_in_at) return <Badge tone="accent" icon={<CheckCircle2 className="h-3 w-3" strokeWidth={1.5} aria-hidden="true" />}>Checked in</Badge>;
  return <Badge tone="positive">Confirmed</Badge>;
}
export function PaymentBadge({ status }: { status: Booking['payment_status'] }) {
  const map = {
    simulated_paid: ['Paid (simulated)', 'neutral'], simulated_refunded: ['Refunded (simulated)', 'warning'], simulated_failed: ['Failed (simulated)', 'negative'],
  } as const;
  const [label, tone] = map[status] ?? [status, 'neutral'];
  return <Badge tone={tone}>{label}</Badge>;
}

/** Cancellation rule mirror: attendees need >24h before start; organizers/admins any time before check-in. */
export function canCancel(b: Booking, role: string | undefined): boolean {
  if (b.status !== 'confirmed' || b.checked_in_at) return false;
  if (role === 'organizer' || role === 'admin') return true;
  return new Date(b.event.starts_at).getTime() - Date.now() > 24 * 3600 * 1000;
}
