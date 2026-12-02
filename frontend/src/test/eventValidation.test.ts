import { dollarsToCents, validateEvent, validateTier, type EventForm, type TierForm } from '@/lib/eventValidation';

const base: EventForm = { title: 'T', description: 'D', category: 'music', venue: 'V', city: 'C', starts: '2031-01-01T10:00', ends: '2031-01-01T12:00' };
const now = new Date('2030-06-01T00:00:00').getTime();

describe('event validation', () => {
  it('accepts a valid event', () => { expect(validateEvent(base, { requireFutureStart: true, now })).toEqual({}); });
  it('requires end after start', () => {
    expect(validateEvent({ ...base, ends: '2031-01-01T09:00' }, { requireFutureStart: true, now }).ends).toMatch(/after the start/);
  });
  it('requires start in the future when asked', () => {
    expect(validateEvent({ ...base, starts: '2029-01-01T10:00', ends: '2029-01-01T11:00' }, { requireFutureStart: true, now }).starts).toMatch(/future/);
    expect(validateEvent({ ...base, starts: '2029-01-01T10:00', ends: '2029-01-01T11:00' }, { requireFutureStart: false, now }).starts).toBeUndefined();
  });
  it('flags required fields', () => {
    const e = validateEvent({ ...base, title: ' ', venue: '' }, { requireFutureStart: true, now });
    expect(e.title).toBeDefined(); expect(e.venue).toBeDefined();
  });
});

describe('tier validation', () => {
  const tier: TierForm = { key: 'a', name: 'GA', price: '25.00', capacity: '100', max: '6', sold: 40 };
  it('parses dollars to cents', () => { expect(dollarsToCents('25.5')).toBe(2550); expect(dollarsToCents('abc')).toBeNull(); });
  it('accepts valid tier', () => { expect(validateTier(tier)).toEqual({}); });
  it('rejects capacity below sold', () => { expect(validateTier({ ...tier, capacity: '30' }).capacity).toMatch(/below 40/); });
  it('rejects bad max per order', () => { expect(validateTier({ ...tier, max: '11' }).max).toBeDefined(); });
});
