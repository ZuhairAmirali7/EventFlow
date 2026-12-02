import { useRef, useState, type ReactNode } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Activity, Cloud, Cpu, Database, HeartPulse, Pause, Play, Radio, Server } from 'lucide-react';
import { api, ApiError } from '@/lib/api';
import { useDocumentTitle, usePageVisible } from '@/lib/hooks';
import { formatBytes, formatDateTime, formatUptime } from '@/lib/format';
import type { SystemInfo } from '@/lib/types';
import { Badge, Card, ErrorState, PageHeader, ProgressBar, Skeleton } from '@/components/ui/Feedback';
import { Button } from '@/components/ui/Button';

const MEM_LIMIT = 512 * 1024 * 1024;
const INSTANCE = 'instance-local (this replica)';

function Panel({ title, icon, children, note = INSTANCE }: { title: string; icon: ReactNode; children: ReactNode; note?: string }) {
  return (
    <Card className="p-6">
      <div className="flex items-start justify-between gap-3"><h2 className="flex items-center gap-2 text-body font-medium text-ink"><span className="text-muted" aria-hidden="true">{icon}</span>{title}</h2>
        <span className="text-right font-mono text-meta text-muted">{note}</span></div>
      <div className="mt-5">{children}</div>
    </Card>
  );
}
const Row = ({ k, v }: { k: string; v: ReactNode }) => <div className="flex min-h-9 items-center justify-between gap-4 py-1.5 text-body"><dt className="text-secondary">{k}</dt><dd className="text-right tabular-nums text-ink [overflow-wrap:anywhere]">{v}</dd></div>;

function RevisionProbe() {
  const [n, setN] = useState(20);
  const [running, setRunning] = useState(false);
  const [done, setDone] = useState(0);
  const [dist, setDist] = useState<Record<string, number>>({});
  const [failures, setFailures] = useState(0);
  const cancelRef = useRef(false);

  const run = async () => {
    cancelRef.current = false; setRunning(true); setDone(0); setDist({}); setFailures(0);
    const counts: Record<string, number> = {}; let fails = 0;
    for (let i = 0; i < n && !cancelRef.current; i++) {
      try {
        const res = await fetch('/api/system/info', { cache: 'no-store', headers: { Accept: 'application/json' } });
        if (!res.ok) throw new Error(String(res.status));
        const info = (await res.json()) as SystemInfo;
        const k = `${info.revision} · ${info.replica}`;
        counts[k] = (counts[k] ?? 0) + 1;
      } catch { fails++; }
      setDone(i + 1); setDist({ ...counts }); setFailures(fails);
    }
    setRunning(false);
  };
  const entries = Object.entries(dist).sort((a, b) => b[1] - a[1]);
  const total = entries.reduce((s, [, c]) => s + c, 0);
  const revisions = new Set(entries.map(([k]) => k.split(' · ')[0]));

  return (
    <Panel title="Revision probe" icon={<Radio className="h-4 w-4" strokeWidth={1.5} />} note="sends sequential requests to /api/system/info">
      <p className="text-body text-secondary">Fire sequential requests and see which revision and replica answers. Useful for verifying canary traffic splits.</p>
      <div className="mt-4 flex flex-wrap items-end gap-3">
        <div><label htmlFor="probe-n" className="mb-1 block text-caption font-medium text-secondary">Requests (10–50)</label>
          <input id="probe-n" type="number" min={10} max={50} value={n} disabled={running} onChange={(e) => setN(Math.max(10, Math.min(50, Number(e.target.value) || 10)))} className="h-10 w-28 rounded-control border border-line bg-raised px-3 font-mono text-body text-ink transition-colors focus:bg-paper disabled:opacity-70" /></div>
        {running ? <Button variant="secondary" onClick={() => { cancelRef.current = true; }}>Stop</Button> : <Button onClick={run}>Run probe</Button>}
        <p className="font-mono text-meta text-muted" aria-live="polite">{done > 0 && `${done}/${n} done${failures ? ` · ${failures} failed` : ''}`}</p>
      </div>
      {entries.length > 0 && (
        <div className="mt-4">
          <p className="mb-2 text-body font-medium text-ink">{revisions.size} revision{revisions.size === 1 ? '' : 's'} observed, {entries.length} replica{entries.length === 1 ? '' : 's'}</p>
          <table className="w-full text-body"><caption className="sr-only">Observed revision and replica distribution</caption>
            <thead><tr className="text-left text-caption font-medium text-secondary"><th scope="col" className="py-2">Revision · replica</th><th scope="col" className="py-2 text-right">Responses</th><th scope="col" className="w-1/3 py-2 pl-4">Share</th></tr></thead>
            <tbody>{entries.map(([k, c]) => (<tr key={k} className="h-11 border-t border-hairline"><td className="py-2 font-mono text-meta [overflow-wrap:anywhere]">{k}</td><td className="py-2 text-right font-mono text-caption tabular-nums">{c}</td>
              <td className="py-2 pl-4"><div className="flex items-center gap-2"><ProgressBar value={c} max={total} label={`${k} share`} /><span className="w-10 text-right font-mono text-meta tabular-nums">{Math.round((c / total) * 100)}%</span></div></td></tr>))}</tbody></table>
        </div>
      )}
    </Panel>
  );
}

export default function Operations() {
  useDocumentTitle('Cloud operations');
  const [paused, setPaused] = useState(false);
  const visible = usePageVisible();
  const interval = paused || !visible ? false : 10_000;
  const ops = useQuery({ queryKey: ['admin-ops'], queryFn: api.adminOperations, refetchInterval: interval, refetchIntervalInBackground: false });
  const info = useQuery({ queryKey: ['sys-info-live'], queryFn: ({ signal }) => api.systemInfo(signal), refetchInterval: interval, refetchIntervalInBackground: false });
  const ready = useQuery({ queryKey: ['health-ready'], queryFn: api.healthReady, refetchInterval: interval, refetchIntervalInBackground: false });

  const o = ops.data;
  const sys = info.data ?? o?.system;
  const rssPct = o ? (o.process.rss_bytes / MEM_LIMIT) * 100 : 0;
  const forbidden = ops.error instanceof ApiError && ops.error.status === 403;

  return (
    <div className="container-page py-10">
      <PageHeader title="Cloud operations" description={<>All metrics below are <span className="font-medium text-ink">{INSTANCE}</span> unless stated otherwise</>}
        actions={<>
          <span className="font-mono text-meta text-muted" aria-live="polite">{paused ? 'Polling paused' : !visible ? 'Auto-paused (tab hidden)' : 'Refreshing every 10 s'}{ops.dataUpdatedAt ? ` · updated ${new Date(ops.dataUpdatedAt).toLocaleTimeString()}` : ''}</span>
          <Button variant="secondary" aria-pressed={paused} onClick={() => setPaused((p) => !p)}>{paused ? <Play className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" /> : <Pause className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />}{paused ? 'Resume' : 'Pause'}</Button>
        </>} />

      {ops.isError && !o ? <ErrorState error={ops.error} onRetry={() => ops.refetch()} title={forbidden ? 'Admin access required' : 'Couldn’t load operations data'} /> : (
        <div className="grid gap-6 lg:grid-cols-2">
          <Panel title="Service" icon={<Server className="h-4 w-4" strokeWidth={1.5} />}>
            {!sys ? <Skeleton className="h-32" /> : <dl className="divide-y divide-hairline">
              <Row k="Version" v={sys.version} /><Row k="Revision" v={<span className="font-mono text-xs">{sys.revision}</span>} /><Row k="Replica" v={<span className="font-mono text-xs">{sys.replica}</span>} />
              <Row k="Environment" v={sys.environment} /><Row k="Started" v={formatDateTime(sys.started_at)} /><Row k="Uptime" v={formatUptime(sys.uptime_seconds)} /></dl>}
          </Panel>

          <Panel title="Health" icon={<HeartPulse className="h-4 w-4" strokeWidth={1.5} />} note="GET /health/ready">
            {!ready.data ? <Skeleton className="h-20" /> : <div>
              <div className="flex items-center gap-3">{ready.data.ok ? <Badge tone="positive">Ready</Badge> : <Badge tone="negative">Not ready</Badge>}
                <span className="text-body text-secondary">{ready.data.ok ? 'Service accepts traffic' : 'Readiness check failed'}</span></div>
              <dl className="mt-3 divide-y divide-hairline">{Object.entries(ready.data.body?.checks ?? {}).map(([k, v]) => <Row key={k} k={k} v={<Badge tone={v === 'ok' ? 'positive' : 'negative'}>{v}</Badge>} />)}</dl></div>}
          </Panel>

          <Panel title="Requests" icon={<Activity className="h-4 w-4" strokeWidth={1.5} />}>
            {!o ? <Skeleton className="h-40" /> : <>
              <p className="mb-2 font-mono text-meta text-muted">Window: {o.requests.window}</p>
              <dl className="divide-y divide-hairline"><Row k="Total requests" v={o.requests.total.toLocaleString()} /><Row k="5xx errors" v={<span className={o.requests.errors_5xx > 0 ? 'font-medium text-negative' : ''}>{o.requests.errors_5xx.toLocaleString()}</span>} />
                <Row k="Latency p50" v={`${o.requests.latency_ms.p50.toFixed(1)} ms`} /><Row k="Latency p95" v={`${o.requests.latency_ms.p95.toFixed(1)} ms`} /><Row k="Latency p99" v={`${o.requests.latency_ms.p99.toFixed(1)} ms`} /></dl>
              <div className="mt-3 flex flex-wrap gap-1.5" aria-label="Requests by status">{Object.entries(o.requests.by_status).map(([s, c]) => <Badge key={s} tone={s.startsWith('5') ? 'negative' : s.startsWith('4') ? 'warning' : 'neutral'}>{s}: {c}</Badge>)}</div></>}
          </Panel>

          <Panel title="Process &amp; database" icon={<Cpu className="h-4 w-4" strokeWidth={1.5} />}>
            {!o ? <Skeleton className="h-40" /> : <>
              <div><div className="mb-2 flex justify-between text-body"><span className="text-secondary">Memory (RSS) vs 512 MiB limit</span><span className="font-mono text-caption tabular-nums text-ink">{formatBytes(o.process.rss_bytes)} · {rssPct.toFixed(0)}%</span></div>
                <ProgressBar value={o.process.rss_bytes} max={MEM_LIMIT} label="Process memory vs 512 MiB limit" tone={rssPct > 90 ? 'negative' : rssPct > 75 ? 'warning' : 'neutral'} /></div>
              <dl className="mt-3 divide-y divide-hairline"><Row k="CPU" v={`${o.process.cpu_percent.toFixed(1)}%`} /><Row k="Threads" v={o.process.threads} /></dl>
              <h3 className="mt-6 flex items-center gap-2 text-body font-medium text-ink"><Database className="h-4 w-4 text-muted" strokeWidth={1.5} aria-hidden="true" />DB pool</h3>
              <dl className="divide-y divide-hairline"><Row k="Status" v={<Badge tone={o.database.status === 'ok' ? 'positive' : 'negative'}>{o.database.status}</Badge>} /><Row k="Pool size" v={o.database.pool_size} /><Row k="Checked out" v={o.database.checked_out} /></dl>
              <div className="mt-2"><ProgressBar value={o.database.checked_out} max={Math.max(1, o.database.pool_size)} label="DB connections in use" /></div></>}
          </Panel>

          <Panel title="Azure Monitor metrics" icon={<Cloud className="h-4 w-4" strokeWidth={1.5} />} note="platform-wide (Azure Monitor)">
            {!o ? <Skeleton className="h-20" /> : o.azure.configured && o.azure.metrics ? (
              <dl className="divide-y divide-hairline">{Object.entries(o.azure.metrics).map(([k, v]) => <Row key={k} k={k} v={typeof v === 'object' ? <code className="font-mono text-meta">{JSON.stringify(v)}</code> : String(v)} />)}</dl>
            ) : <p className="rounded-control bg-raised p-4 text-body text-secondary">Azure Monitor metrics are not configured. Open Azure Portal → Container App → Metrics{o.azure.portal_hint ? <span className="mt-1 block text-meta text-muted">{o.azure.portal_hint}</span> : null}</p>}
          </Panel>

          <RevisionProbe />
        </div>
      )}
    </div>
  );
}
