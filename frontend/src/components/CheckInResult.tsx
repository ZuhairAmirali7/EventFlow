import { AlertTriangle, Ban, CheckCircle2, ShieldX, XCircle } from 'lucide-react';
import type { Booking } from '@/lib/types';
import { formatDateTimeTz } from '@/lib/format';
import { ApiError } from '@/lib/api';
import { cn } from '@/lib/cn';

export type CheckInOutcome =
  | { kind: 'checked_in'; booking: Booking }
  | { kind: 'already'; checkedInAt: string | null; booking?: Booking }
  | { kind: 'invalid' }
  | { kind: 'wrong_event' }
  | { kind: 'cancelled' }
  | { kind: 'error'; message: string };

export function outcomeFromError(e: unknown): CheckInOutcome {
  if (e instanceof ApiError) {
    if (e.code === 'ALREADY_CHECKED_IN' || (e.status === 409 && 'checked_in_at' in e.details)) return { kind: 'already', checkedInAt: (e.details as { checked_in_at?: string }).checked_in_at ?? null };
    if (e.code === 'INVALID_STATE') return { kind: 'cancelled' };
    if (e.status === 404) return { kind: 'invalid' };
    if (e.status === 403) return { kind: 'wrong_event' };
    return { kind: 'error', message: e.message };
  }
  return { kind: 'error', message: 'Unexpected error' };
}

// Door-mode tones: dark-adjusted, each state also carries an icon and a plain-words title.
const styles = {
  success: { box: 'border-door-positive/40 bg-door-positive-soft', icon: 'text-door-positive' },
  warn: { box: 'border-door-warning/40 bg-door-warning-soft', icon: 'text-door-warning' },
  danger: { box: 'border-door-negative/40 bg-door-negative-soft', icon: 'text-door-negative' },
} as const;

export function CheckInResultCard({ outcome }: { outcome: CheckInOutcome }) {
  let tone: keyof typeof styles = 'danger'; let title = ''; let detail = ''; let Icon: typeof CheckCircle2 = XCircle;
  let booking: Booking | undefined;
  switch (outcome.kind) {
    case 'checked_in': tone = 'success'; title = 'Checked in'; detail = 'Ticket is valid, let the guest in'; booking = outcome.booking; Icon = CheckCircle2; break;
    case 'already': tone = 'warn'; title = 'Already checked in'; detail = outcome.checkedInAt ? `This ticket was used at ${formatDateTimeTz(outcome.checkedInAt)}` : 'This ticket has already been used'; Icon = AlertTriangle; break;
    case 'invalid': tone = 'danger'; title = 'Invalid ticket'; detail = 'No booking matches this token. Check the code and try again'; Icon = XCircle; break;
    case 'wrong_event': tone = 'danger'; title = 'Wrong event'; detail = 'This ticket belongs to an event you do not manage'; Icon = ShieldX; break;
    case 'cancelled': tone = 'danger'; title = 'Booking cancelled'; detail = 'This booking was cancelled and cannot be used for entry'; Icon = Ban; break;
    case 'error': tone = 'danger'; title = 'Check-in failed'; detail = outcome.message; Icon = XCircle; break;
  }
  const s = styles[tone];
  return (
    <div role="status" aria-live="assertive" data-result={outcome.kind} className={cn('rounded-panel border p-6 text-door-ink sm:p-8', s.box)}>
      <div className="flex items-start gap-5">
        <Icon className={cn('h-12 w-12 shrink-0', s.icon)} strokeWidth={1.5} aria-hidden="true" />
        <div className="min-w-0">
          <p className="text-3xl font-medium leading-tight">{title}</p>
          <p className="mt-2 text-lg text-door-secondary">{detail}</p>
          {booking && (
            <dl className="mt-6 grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-body">
              <dt className="text-door-muted">Reference</dt><dd className="font-mono font-medium">{booking.reference}</dd>
              <dt className="text-door-muted">Event</dt><dd>{booking.event.title}</dd>
              <dt className="text-door-muted">Tickets</dt><dd>{booking.items.map((i) => `${i.quantity} × ${i.tier_name}`).join(', ')}</dd>
              {booking.attendee && <><dt className="text-door-muted">Attendee</dt><dd>{booking.attendee.name}</dd></>}
            </dl>
          )}
        </div>
      </div>
    </div>
  );
}
