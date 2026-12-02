import { availability, computeFee, computeTotals, eventImage, formatUptime } from '@/lib/format';

describe('fee calculation (server parity)', () => {
  it.each([
    [0, 0], [10, 1], [9, 0], [30, 2], [50, 3], [5000, 250], [2500, 125], [1999, 100], [1990, 100], [1989, 99],
  ])('fee(%i) = %i using half-up rounding', (sub, fee) => {
    expect(computeFee(sub)).toBe(fee);
  });
  it('matches Math.round(subtotal*5/100) for a range of values', () => {
    for (let s = 0; s < 5000; s += 7) expect(computeFee(s)).toBe(Math.floor((s * 5) / 100 + 0.5));
  });
  it('computes totals across multiple lines', () => {
    const t = computeTotals([{ tierId: 1, unitPriceCents: 2500, quantity: 2 }, { tierId: 2, unitPriceCents: 999, quantity: 1 }]);
    expect(t).toEqual({ subtotal: 5999, fee: 300, total: 6299 });
  });
});

describe('availability + helpers', () => {
  it('flags sold out, almost sold out and available', () => {
    expect(availability(0, 100).kind).toBe('sold_out');
    expect(availability(8, 400).kind).toBe('almost');
    expect(availability(20, 200).kind).toBe('almost');
    expect(availability(180, 400)).toEqual({ kind: 'available', label: '180 left' });
  });
  it('falls back for missing or external image urls', () => {
    expect(eventImage(null)).toBe('/images/events/fallback.svg');
    expect(eventImage('https://evil.example/x.png')).toBe('/images/events/fallback.svg');
    expect(eventImage('/images/events/tech-1.svg')).toBe('/images/events/tech-1.svg');
  });
  it('formats uptime', () => { expect(formatUptime(3725)).toBe('1h 2m 5s'); });
});
