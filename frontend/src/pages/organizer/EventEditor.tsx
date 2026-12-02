import { useEffect, useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, Trash2 } from 'lucide-react';
import { api, ApiError } from '@/lib/api';
import { useDocumentTitle } from '@/lib/hooks';
import { IMAGE_CHOICES, isoToLocalInput, localInputToIso, timeZoneName } from '@/lib/format';
import { dollarsToCents, validateEvent, validateTier, type EventForm, type TierForm } from '@/lib/eventValidation';
import { CATEGORIES, type Category, type EventDetail, type TierInput } from '@/lib/types';
import { Button } from '@/components/ui/Button';
import { Input, Select, Textarea } from '@/components/ui/Form';
import { Card, ErrorState, PageHeader, Skeleton } from '@/components/ui/Feedback';
import { useToast } from '@/components/ui/Toast';
import { cn } from '@/lib/cn';

let keySeq = 0;
const newTier = (): TierForm => ({ key: `n${++keySeq}`, name: '', price: '25', capacity: '100', max: '6', sold: 0 });
const emptyForm: EventForm = { title: '', description: '', category: '', venue: '', city: '', starts: '', ends: '' };

function fromEvent(e: EventDetail): { form: EventForm; image: string; tiers: TierForm[] } {
  return {
    form: { title: e.title, description: e.description, category: e.category, venue: e.venue, city: e.city, starts: isoToLocalInput(e.starts_at), ends: isoToLocalInput(e.ends_at) },
    image: e.image_url ?? '',
    tiers: e.tiers.map((t) => ({ key: `t${t.id}`, id: t.id, name: t.name, price: (t.price_cents / 100).toFixed(2), capacity: String(t.capacity), max: String(t.max_per_order), sold: t.sold })),
  };
}

export default function EventEditor() {
  const { id } = useParams();
  const editing = !!id;
  useDocumentTitle(editing ? 'Edit event' : 'New event');
  const nav = useNavigate();
  const qc = useQueryClient();
  const { toast } = useToast();
  const existing = useQuery({ queryKey: ['org-event', id], queryFn: () => api.getEvent(id!), enabled: editing });
  const [form, setForm] = useState<EventForm>(emptyForm);
  const [image, setImage] = useState<string>(IMAGE_CHOICES[0]);
  const [tiers, setTiers] = useState<TierForm[]>([newTier()]);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [tierErrors, setTierErrors] = useState<Record<string, Record<string, string>>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    if (existing.data && !loaded) { const s = fromEvent(existing.data); setForm(s.form); setImage(s.image); setTiers(s.tiers.length ? s.tiers : [newTier()]); setLoaded(true); }
  }, [existing.data, loaded]);

  const set = (k: keyof EventForm) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const setTier = (key: string, patch: Partial<TierForm>) => setTiers((l) => l.map((t) => (t.key === key ? { ...t, ...patch } : t)));

  const save = useMutation({
    mutationFn: async () => {
      const toInput = (t: TierForm): TierInput => ({ ...(t.id ? { id: t.id } : {}), name: t.name.trim(), price_cents: dollarsToCents(t.price) ?? 0, capacity: Number(t.capacity), max_per_order: Number(t.max) });
      const base = { title: form.title.trim(), description: form.description.trim(), category: form.category as Category, venue: form.venue.trim(), city: form.city.trim(), starts_at: localInputToIso(form.starts), ends_at: localInputToIso(form.ends), image_url: image || null };
      if (!editing) return api.createEvent({ ...base, tiers: tiers.map(toInput) });
      await api.updateEvent(Number(id), base);
      return api.putTiers(Number(id), tiers.map(toInput));
    },
    onSuccess: (ev) => {
      toast(editing ? 'Event saved' : 'Event created as a draft. Publish it when you are ready');
      void qc.invalidateQueries({ queryKey: ['org-events'] }); void qc.invalidateQueries({ queryKey: ['org-event'] }); void qc.invalidateQueries({ queryKey: ['events'] });
      nav(editing ? '/organizer/events' : `/organizer/events/${ev.id}/edit`);
    },
    onError: (e) => {
      if (e instanceof ApiError) {
        const tid = Number((e.details as { tier_id?: number }).tier_id);
        const tier = tiers.find((t) => t.id === tid);
        if (e.status === 409 && tier) setTierErrors({ [tier.key]: { capacity: e.message } });
        const fields = (e.details as { fields?: Record<string, string> }).fields;
        // server uses API field names; the form keys starts/ends differ from starts_at/ends_at
        if (fields) setErrors(Object.fromEntries(Object.entries(fields).map(([k, v]) => [k === 'starts_at' ? 'starts' : k === 'ends_at' ? 'ends' : k, v])));
        setFormError(`${e.message}${e.requestId ? ` (request id ${e.requestId})` : ''}`);
      } else setFormError('Could not save the event');
    },
  });

  const submit = (ev: FormEvent) => {
    ev.preventDefault(); setFormError(null);
    const startChanged = !editing || !existing.data || form.starts !== isoToLocalInput(existing.data.starts_at);
    const errs = validateEvent(form, { requireFutureStart: startChanged });
    const tErrs: Record<string, Record<string, string>> = {};
    if (tiers.length === 0) errs.tiers = 'Add at least one ticket tier';
    tiers.forEach((t) => { const te = validateTier(t); if (Object.keys(te).length) tErrs[t.key] = te; });
    setErrors(errs); setTierErrors(tErrs);
    if (Object.keys(errs).length || Object.keys(tErrs).length) { setFormError('Please fix the highlighted fields'); return; }
    save.mutate();
  };

  if (editing && existing.isPending) return <div aria-busy="true"><Skeleton className="h-10 w-64" /><Skeleton className="mt-6 h-96" /></div>;
  if (editing && existing.isError) return <ErrorState error={existing.error} onRetry={() => existing.refetch()} />;

  return (
    <form onSubmit={submit} noValidate className="max-w-4xl">
      <PageHeader title={editing ? 'Edit event' : 'New event'} description={`Times are in your local time zone (${timeZoneName()})`}
        actions={<><Link to="/organizer/events" className="link text-caption">Cancel</Link><Button type="submit" loading={save.isPending}>{editing ? 'Save changes' : 'Create draft'}</Button></>} />
      {formError && <div role="alert" className="mb-4 rounded-control border border-negative/25 bg-negative-soft px-4 py-3 text-caption text-ink">{formError}</div>}

      <div className="space-y-6">
        <Card className="space-y-4 p-6">
          <h2 className="text-body font-medium text-ink">Details</h2>
          <Input label="Title" value={form.title} onChange={set('title')} error={errors.title} maxLength={200} required />
          <Textarea label="Description" rows={5} value={form.description} onChange={set('description')} error={errors.description} required />
          <div className="grid gap-4 sm:grid-cols-2">
            <Select label="Category" value={form.category} onChange={set('category')} error={errors.category} required>
              <option value="">Select a category</option>{CATEGORIES.map((c) => <option key={c} value={c} className="capitalize">{c[0].toUpperCase() + c.slice(1)}</option>)}
            </Select>
            <span className="hidden sm:block" />
            <Input label="Venue" value={form.venue} onChange={set('venue')} error={errors.venue} required />
            <Input label="City" value={form.city} onChange={set('city')} error={errors.city} required />
            <Input label="Starts" type="datetime-local" value={form.starts} onChange={set('starts')} error={errors.starts} required />
            <Input label="Ends" type="datetime-local" value={form.ends} onChange={set('ends')} error={errors.ends} min={form.starts || undefined} required />
          </div>
        </Card>

        <Card className="p-6">
          <fieldset>
            <legend className="text-body font-medium text-ink">Event image</legend>
            <p className="mt-1 text-caption text-secondary">Pick one of the bundled artworks</p>
            <div className="mt-3 grid grid-cols-4 gap-2 sm:grid-cols-8">
              {IMAGE_CHOICES.map((src) => (
                <label key={src} className={cn('relative cursor-pointer overflow-hidden rounded-control ring-2 ring-offset-2 ring-offset-paper transition-shadow', image === src ? 'ring-accent' : 'ring-transparent hover:ring-line')}>
                  <input type="radio" name="image" value={src} checked={image === src} onChange={() => setImage(src)} className="peer sr-only" />
                  <img src={src} alt={src.split('/').pop()?.replace('.svg', '').replace('-', ' ') ?? 'artwork'} className="aspect-video w-full object-cover" loading="lazy" />
                  <span className="pointer-events-none absolute inset-0 rounded-control peer-focus-visible:ring-2 peer-focus-visible:ring-accent" />
                </label>
              ))}
            </div>
          </fieldset>
        </Card>

        <Card className="p-6">
          <div className="flex items-center justify-between"><h2 className="text-body font-medium text-ink">Ticket tiers &amp; inventory</h2>
            <Button type="button" variant="secondary" size="sm" onClick={() => setTiers((l) => [...l, newTier()])}><Plus className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />Add tier</Button></div>
          {errors.tiers && <p role="alert" className="mt-2 text-caption font-medium text-negative">{errors.tiers}</p>}
          <ul className="mt-4 divide-y divide-hairline">
            {tiers.map((t, i) => {
              const te = tierErrors[t.key] ?? {};
              return (
                <li key={t.key} className="py-5 first:pt-1 last:pb-0">
                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                    <Input label={`Tier ${i + 1} name`} value={t.name} onChange={(e) => setTier(t.key, { name: e.target.value })} error={te.name} />
                    <Input label="Price (USD)" inputMode="decimal" value={t.price} onChange={(e) => setTier(t.key, { price: e.target.value })} error={te.price} />
                    <Input label="Capacity" inputMode="numeric" value={t.capacity} onChange={(e) => setTier(t.key, { capacity: e.target.value })} error={te.capacity} hint={t.sold ? `${t.sold} sold` : undefined} />
                    <Input label="Max per order" inputMode="numeric" value={t.max} onChange={(e) => setTier(t.key, { max: e.target.value })} error={te.max} />
                  </div>
                  <div className="mt-2 flex justify-end">
                    <Button type="button" variant="ghost" size="sm" disabled={t.sold > 0 || tiers.length === 1} onClick={() => setTiers((l) => l.filter((x) => x.key !== t.key))}
                      aria-label={`Remove tier ${i + 1}`} title={t.sold > 0 ? 'Tiers with sales cannot be removed' : undefined}><Trash2 className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />Remove</Button>
                  </div>
                </li>
              );
            })}
          </ul>
        </Card>
      </div>
    </form>
  );
}
