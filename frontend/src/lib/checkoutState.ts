import type { Category } from './types';

export interface ReservationLine { tierId: number; tierName: string; unitPriceCents: number; quantity: number }
export interface Reservation {
  eventId: number; eventSlug: string; eventTitle: string; eventStartsAt: string; venue: string; city: string;
  category: Category; imageUrl: string | null; currency: string; lines: ReservationLine[];
}
const KEY = 'ef_reservation';

export function saveReservation(r: Reservation) { try { sessionStorage.setItem(KEY, JSON.stringify(r)); } catch { /* ignore */ } }
export function loadReservation(): Reservation | null {
  try {
    const raw = sessionStorage.getItem(KEY);
    if (!raw) return null;
    const r = JSON.parse(raw) as Reservation;
    return r && Array.isArray(r.lines) && r.lines.length ? r : null;
  } catch { return null; }
}
export function clearReservation() { try { sessionStorage.removeItem(KEY); } catch { /* ignore */ } }
