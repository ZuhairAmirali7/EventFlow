export type Role = 'attendee' | 'organizer' | 'admin';
export type EventStatus = 'draft' | 'published' | 'cancelled';
export type Category = 'music' | 'tech' | 'sports' | 'arts' | 'food' | 'business' | 'comedy' | 'community';
export type BookingStatus = 'confirmed' | 'cancelled';
export type PaymentStatus = 'simulated_paid' | 'simulated_refunded' | 'simulated_failed';

export const CATEGORIES: Category[] = ['music', 'tech', 'sports', 'arts', 'food', 'business', 'comedy', 'community'];

export interface User { id: number; email: string; name: string; role: Role }
export interface AuthResponse { access_token: string; token_type: 'bearer'; expires_in: number; user: User }

export interface Paginated<T> { items: T[]; page: number; page_size: number; total: number }

export interface EventSummary {
  id: number; slug: string; title: string; category: Category; venue: string; city: string;
  starts_at: string; ends_at: string; image_url: string | null; status: EventStatus;
  min_price_cents: number | null; currency: string; remaining: number; capacity: number;
  sold?: number;
}
export interface TicketTier {
  id: number; name: string; price_cents: number; capacity: number; sold: number;
  remaining: number; max_per_order: number; sort_order: number;
}
export interface EventDetail extends EventSummary {
  description: string; organizer: { id: number; name: string }; tiers: TicketTier[];
}
export interface CategoryCount { category: Category; count: number }

export interface BookingItem { tier_id: number; tier_name: string; quantity: number; unit_price_cents: number; subtotal_cents: number }
export interface Booking {
  id: number; reference: string; status: BookingStatus; payment_status: PaymentStatus;
  event: EventSummary; items: BookingItem[]; subtotal_cents: number; fee_cents: number; total_cents: number;
  currency: string; ticket_token?: string | null; ticket_url?: string | null; checked_in_at: string | null; created_at: string; cancelled_at: string | null;
  attendee?: { id: number; name: string; email: string } | null;
}
export interface Activity {
  id: number; action: string; actor_id: number | null; actor_role: string | null; entity_type: string;
  entity_id: string; summary: string; created_at: string;
}

export interface CreateBookingBody {
  event_id: number; items: { tier_id: number; quantity: number }[]; simulate_payment: 'success' | 'fail';
}

export interface TierInput { id?: number; name: string; price_cents: number; capacity: number; max_per_order: number }
export interface EventInput {
  title: string; description: string; category: Category; venue: string; city: string;
  starts_at: string; ends_at: string; image_url?: string | null;
}
export interface EventCreateBody extends EventInput { tiers: TierInput[] }

export interface Dashboard {
  totals: { events: number; published: number; bookings: number; tickets_sold: number; revenue_cents: number; sell_through_pct: number; checked_in: number };
  trend: { date: string; bookings: number; tickets: number; revenue_cents: number }[];
  upcoming: (EventSummary & { sold: number })[];
  recent_activity: Activity[];
  revenue_is_simulated: boolean;
}

export interface CheckInResponse { result: 'checked_in'; booking: Booking }

export interface SystemInfo {
  app: string; version: string; revision: string; replica: string; started_at: string;
  uptime_seconds: number; environment: string;
}
export interface AdminOperations {
  system: SystemInfo;
  process: { rss_bytes: number; cpu_percent: number; threads: number };
  requests: { total: number; errors_5xx: number; by_status: Record<string, number>; latency_ms: { p50: number; p95: number; p99: number }; window: string };
  database: { status: string; pool_size: number; checked_out: number };
  azure: { configured: boolean; metrics: Record<string, unknown> | null; portal_hint?: string };
}
export interface ReadyResponse { status: string; checks: Record<string, string> }

export interface BookingFilters { q?: string; event_id?: number | string; status?: string; page?: number; page_size?: number }
export interface EventFilters {
  q?: string; category?: string; date_from?: string; date_to?: string; upcoming?: boolean;
  sort?: 'date' | 'price'; page?: number; page_size?: number;
}

export interface UserFile { blob: string; name: string; size: number; last_modified: string }
export interface FileList { items: UserFile[]; max_bytes: number }
export interface UploadTicket { blob: string; upload_url: string; expires_in: number; headers: Record<string, string> }
