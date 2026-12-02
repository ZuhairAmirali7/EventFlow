export interface EventForm { title: string; description: string; category: string; venue: string; city: string; starts: string; ends: string }
export interface TierForm { key: string; id?: number; name: string; price: string; capacity: string; max: string; sold: number }

export function dollarsToCents(v: string): number | null {
  if (!/^\d+(\.\d{1,2})?$/.test(v.trim())) return null;
  return Math.round(parseFloat(v) * 100);
}

export function validateEvent(f: EventForm, opts: { requireFutureStart: boolean; now?: number }): Record<string, string> {
  const e: Record<string, string> = {};
  if (!f.title.trim()) e.title = 'Title is required';
  if (!f.description.trim()) e.description = 'Description is required';
  if (!f.category) e.category = 'Choose a category';
  if (!f.venue.trim()) e.venue = 'Venue is required';
  if (!f.city.trim()) e.city = 'City is required';
  const now = opts.now ?? Date.now();
  const s = f.starts ? new Date(f.starts).getTime() : NaN;
  const en = f.ends ? new Date(f.ends).getTime() : NaN;
  if (!f.starts || Number.isNaN(s)) e.starts = 'Start date and time are required';
  else if (opts.requireFutureStart && s <= now) e.starts = 'Start must be in the future';
  if (!f.ends || Number.isNaN(en)) e.ends = 'End date and time are required';
  else if (!Number.isNaN(s) && en <= s) e.ends = 'End must be after the start';
  return e;
}

export function validateTier(t: TierForm): Record<string, string> {
  const e: Record<string, string> = {};
  if (!t.name.trim()) e.name = 'Name is required';
  const cents = dollarsToCents(t.price);
  if (cents === null || cents > 1_000_000) e.price = 'Enter a price between 0 and 10,000.00';
  const cap = Number(t.capacity);
  if (!Number.isInteger(cap) || cap < 1 || cap > 100000) e.capacity = 'Capacity must be 1–100,000';
  else if (cap < t.sold) e.capacity = `Capacity cannot be below ${t.sold} already sold`;
  const max = Number(t.max);
  if (!Number.isInteger(max) || max < 1 || max > 10) e.max = 'Max per order must be 1–10';
  return e;
}
