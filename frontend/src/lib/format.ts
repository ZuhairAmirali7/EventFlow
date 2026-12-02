export const FEE_PERCENT = 5;

/** Mirrors the server: round half-up of subtotal * 5 / 100 using integer arithmetic. */
export function computeFee(subtotalCents: number): number {
  return Math.floor((subtotalCents * FEE_PERCENT + 50) / 100);
}

export interface PriceLine { tierId: number; unitPriceCents: number; quantity: number }
export function computeTotals(lines: PriceLine[]) {
  const subtotal = lines.reduce((s, l) => s + l.unitPriceCents * l.quantity, 0);
  const fee = computeFee(subtotal);
  return { subtotal, fee, total: subtotal + fee };
}

export function formatMoney(cents: number, currency = 'USD'): string {
  return new Intl.NumberFormat(undefined, { style: 'currency', currency, minimumFractionDigits: cents % 100 === 0 ? 0 : 2 }).format(cents / 100);
}
export function formatMoneyFull(cents: number, currency = 'USD'): string {
  return new Intl.NumberFormat(undefined, { style: 'currency', currency }).format(cents / 100);
}

export function timeZoneName(date: Date = new Date()): string {
  try {
    const part = new Intl.DateTimeFormat(undefined, { timeZoneName: 'short' }).formatToParts(date).find((p) => p.type === 'timeZoneName');
    return part?.value ?? Intl.DateTimeFormat().resolvedOptions().timeZone;
  } catch { return 'local time'; }
}
export function formatDateTime(iso: string): string {
  const d = new Date(iso);
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(d);
}
export function formatDateTimeTz(iso: string): string {
  return `${formatDateTime(iso)} ${timeZoneName(new Date(iso))}`;
}
export function formatDateLong(iso: string): string {
  return new Intl.DateTimeFormat(undefined, { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' }).format(new Date(iso));
}
export function formatTime(iso: string): string {
  return new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' }).format(new Date(iso));
}
export function dateParts(iso: string) {
  const d = new Date(iso);
  return {
    month: new Intl.DateTimeFormat(undefined, { month: 'short' }).format(d),
    day: new Intl.DateTimeFormat(undefined, { day: 'numeric' }).format(d),
    weekday: new Intl.DateTimeFormat(undefined, { weekday: 'short' }).format(d),
  };
}
export function formatBytes(bytes: number): string {
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KiB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MiB`;
}
export function formatUptime(seconds: number): string {
  const s = Math.floor(seconds);
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  if (d > 0) return `${d}d ${h}h ${m}m`;
  if (h > 0) return `${h}h ${m}m ${s % 60}s`;
  if (m > 0) return `${m}m ${s % 60}s`;
  return `${s}s`;
}
/** Convert an ISO UTC string to the value format of <input type="datetime-local"> in local time. */
export function isoToLocalInput(iso: string): string {
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
export function localInputToIso(v: string): string { return new Date(v).toISOString(); }

export type Availability = { kind: 'sold_out' | 'almost' | 'available'; label: string };
export function availability(remaining: number, capacity: number): Availability {
  if (remaining <= 0) return { kind: 'sold_out', label: 'Sold out' };
  if (remaining <= 10 || (capacity > 0 && remaining / capacity <= 0.1)) return { kind: 'almost', label: 'Almost sold out' };
  return { kind: 'available', label: `${remaining} left` };
}
export function eventImage(url: string | null | undefined): string {
  return url && url.startsWith('/') ? url : '/images/events/fallback.svg';
}
export const IMAGE_CHOICES = ['music', 'tech', 'sports', 'arts', 'food', 'business', 'comedy', 'community']
  .flatMap((c) => [1, 2].map((n) => `/images/events/${c}-${n}.svg`));
