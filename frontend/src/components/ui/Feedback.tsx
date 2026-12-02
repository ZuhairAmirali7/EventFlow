import type { ReactNode } from 'react';
import { AlertTriangle, Inbox, RefreshCw } from 'lucide-react';
import { cn } from '@/lib/cn';
import { ApiError } from '@/lib/api';
import { Button } from './Button';

export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden="true" className={cn('skeleton', className)} />;
}

export function EmptyState({ title, description, action, icon }: { title: string; description?: string; action?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-start rounded-card border border-hairline bg-paper px-6 py-10 sm:items-center sm:text-center">
      <div className="mb-3 text-muted">{icon ?? <Inbox className="h-5 w-5" strokeWidth={1.5} aria-hidden="true" />}</div>
      <h3 className="text-body font-medium text-ink">{title}</h3>
      {description && <p className="mt-1 max-w-md text-caption text-secondary">{description}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return 'Something went wrong';
}

export function ErrorState({ error, onRetry, title = 'Something went wrong' }: { error?: unknown; onRetry?: () => void; title?: string }) {
  const requestId = error instanceof ApiError ? error.requestId : null;
  const code = error instanceof ApiError ? error.code : null;
  return (
    <div role="alert" className="flex flex-col items-start rounded-card border border-negative/25 bg-negative-soft px-6 py-8 sm:items-center sm:text-center">
      <AlertTriangle className="mb-3 h-5 w-5 text-negative" strokeWidth={1.5} aria-hidden="true" />
      <h3 className="text-body font-medium text-ink">{title}</h3>
      <p className="mt-1 max-w-md text-caption text-secondary">{errorMessage(error)}</p>
      {(requestId || code) && (
        <p className="mt-2 font-mono text-meta text-muted">
          {code && <span>code: {code}</span>}{code && requestId && ' · '}{requestId && <span>request id: {requestId}</span>}
        </p>
      )}
      {onRetry && <Button className="mt-5" variant="secondary" onClick={onRetry}><RefreshCw className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />Try again</Button>}
    </div>
  );
}

export type Tone = 'neutral' | 'accent' | 'positive' | 'warning' | 'negative';
const tones: Record<Tone, string> = {
  neutral: 'bg-raised text-secondary',
  accent: 'bg-accent-soft text-ink',
  positive: 'bg-positive-soft text-positive',
  warning: 'bg-warning-soft text-warning',
  negative: 'bg-negative-soft text-negative',
};
export function Badge({ tone = 'neutral', children, className, icon }: { tone?: Tone; children: ReactNode; className?: string; icon?: ReactNode }) {
  return (
    <span className={cn('inline-flex h-6 items-center gap-1 rounded-tag px-2 text-meta font-medium', tones[tone], className)}>
      {icon}{children}
    </span>
  );
}

export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={cn('card', className)}>{children}</div>;
}

export function PageHeader({ title, description, actions }: { title: string; description?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-8 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="font-serif text-title-sm font-normal text-ink sm:text-title">{title}</h1>
        {description && <p className="mt-2 text-body text-secondary">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function ProgressBar({ value, max = 100, label, tone = 'neutral' }: { value: number; max?: number; label: string; tone?: 'neutral' | 'warning' | 'negative' }) {
  const pct = Math.max(0, Math.min(100, max > 0 ? (value / max) * 100 : 0));
  const color = tone === 'negative' ? 'bg-negative' : tone === 'warning' ? 'bg-warning' : 'bg-secondary';
  return (
    <div role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={max} aria-valuenow={Math.round(value)} className="h-1 w-full overflow-hidden rounded-sm bg-raised">
      <div className={cn('h-full rounded-sm', color)} style={{ width: `${pct}%` }} />
    </div>
  );
}
