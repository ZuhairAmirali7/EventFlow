import { lazy, Suspense, useEffect, useRef, useState, type FormEvent } from 'react';
import { Camera, CameraOff, Loader2, ScanLine } from 'lucide-react';
import { api } from '@/lib/api';
import { useDocumentTitle } from '@/lib/hooks';
import { cn } from '@/lib/cn';
import { CheckInResultCard, outcomeFromError, type CheckInOutcome } from '@/components/CheckInResult';

const QrScanner = lazy(() => import('@/components/QrScanner'));

const doorBtn = 'inline-flex h-14 items-center justify-center gap-2 rounded-control px-6 text-lg font-medium transition-[color,background-color,border-color,transform] active:scale-[0.98] disabled:cursor-not-allowed';

/** Door mode: the organizer shell switches this content area to the dark palette. */
export default function CheckIn() {
  useDocumentTitle('Check-in');
  const [token, setToken] = useState('');
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<CheckInOutcome | null>(null);
  const [camera, setCamera] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const busyRef = useRef(false);
  useEffect(() => { inputRef.current?.focus(); }, []);

  const run = async (raw: string) => {
    const t = raw.trim();
    if (!t || busyRef.current) return;
    busyRef.current = true; setBusy(true);
    try { const r = await api.checkIn(t); setOutcome({ kind: 'checked_in', booking: r.booking }); }
    catch (e) { setOutcome(outcomeFromError(e)); }
    finally { busyRef.current = false; setBusy(false); setToken(''); inputRef.current?.focus(); }
  };
  const submit = (e: FormEvent) => { e.preventDefault(); void run(token); };

  return (
    <div className="mx-auto max-w-2xl">
      <div className="mb-8">
        <h1 className="font-serif text-title-sm font-normal text-door-ink sm:text-title">Check-in</h1>
        <p className="mt-2 text-lg text-door-secondary">Scan a ticket QR code or paste the ticket token</p>
      </div>
      <form onSubmit={submit} className="space-y-4">
        <div>
          <label htmlFor="token" className="mb-2 block text-body font-medium text-door-secondary">Ticket token</label>
          <input id="token" ref={inputRef} value={token} onChange={(e) => setToken(e.target.value)} autoFocus autoComplete="off" spellCheck={false}
            placeholder="Paste or scan the token" className="block h-16 w-full rounded-control border border-door-line bg-door-card px-4 font-mono text-xl text-door-ink transition-colors placeholder:font-sans placeholder:text-door-muted focus:bg-door-raised" />
        </div>
        <div className="flex flex-wrap gap-3">
          <button type="submit" disabled={busy || !token.trim()} aria-busy={busy || undefined}
            className={cn(doorBtn, 'bg-door-accent text-door-bg hover:brightness-110 disabled:bg-door-raised disabled:text-door-muted disabled:hover:brightness-100')}>
            {busy ? <Loader2 className="h-5 w-5 animate-spin" strokeWidth={1.5} aria-hidden="true" /> : <ScanLine className="h-5 w-5" strokeWidth={1.5} aria-hidden="true" />}Check in
          </button>
          <button type="button" onClick={() => setCamera((c) => !c)}
            className={cn(doorBtn, 'border border-door-line text-door-ink hover:bg-door-raised')}>
            {camera ? <CameraOff className="h-5 w-5" strokeWidth={1.5} aria-hidden="true" /> : <Camera className="h-5 w-5" strokeWidth={1.5} aria-hidden="true" />}{camera ? 'Stop camera' : 'Scan with camera'}
          </button>
        </div>
        {camera && (
          <Suspense fallback={<p className="text-caption text-door-muted">Loading scanner…</p>}>
            <QrScanner onScan={(t) => { setCamera(false); void run(t); }} onError={(m) => { setCamera(false); setOutcome({ kind: 'error', message: m }); }} />
          </Suspense>
        )}
      </form>
      <div className="mt-8" aria-live="assertive">{outcome && <CheckInResultCard outcome={outcome} />}</div>
    </div>
  );
}
