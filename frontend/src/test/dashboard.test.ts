import { trendSummary } from '@/pages/organizer/Dashboard';

describe('trendSummary', () => {
  it('describes the trend in text for screen readers', () => {
    const s = trendSummary([
      { date: '2030-01-01', bookings: 2, tickets: 4, revenue_cents: 10000 },
      { date: '2030-01-02', bookings: 5, tickets: 7, revenue_cents: 17500 },
    ], 7);
    expect(s).toContain('7 bookings');
    expect(s).toContain('11 tickets');
    expect(s).toContain('2030-01-02 with 5 bookings');
  });
  it('handles empty data', () => { expect(trendSummary([], 30)).toMatch(/No bookings/); });
});
