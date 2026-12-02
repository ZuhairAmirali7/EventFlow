import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { dateParts, formatTime, timeZoneName } from '@/lib/format';
import { cn } from '@/lib/cn';
import { Perforation } from './Perforation';

export interface TicketLine { label: string; value?: string; strong?: boolean }
export interface TicketProps {
  id?: string;
  title: string;
  startsAt: string;
  venue: string;
  city: string;
  lines?: TicketLine[];
  serial?: string;
  serialLabel?: string;
  /** Content for the stub: a QR code, or price and availability. */
  stub: ReactNode;
  /** Optional row above the title, for status badges. */
  status?: ReactNode;
  /** When set the title becomes a link that covers the whole ticket. */
  href?: string;
  titleAs?: 'h1' | 'h2' | 'h3';
  className?: string;
  ariaLabel?: string;
  size?: 'md' | 'lg';
}

/** A paper ticket: main part and stub, torn apart by a perforation. Flat paper, depth from shadow only. */
export function Ticket({ id, title, startsAt, venue, city, lines, serial, serialLabel, stub, status, href, titleAs: Title = 'h2', className, ariaLabel, size = 'md' }: TicketProps) {
  const { month, day, weekday } = dateParts(startsAt);
  const tz = timeZoneName(new Date(startsAt));
  return (
    <section id={id} aria-label={ariaLabel ?? 'Ticket'} className={cn('relative flex flex-col rounded-panel border border-hairline bg-paper shadow-float md:flex-row', className)}>
      <div className={cn('flex min-w-0 flex-1 gap-5 p-6 sm:gap-6', size === 'lg' ? 'sm:p-10' : 'sm:p-8')}>
        <div className={cn('flex w-16 shrink-0 flex-col items-start', size === 'lg' ? 'sm:w-24' : 'sm:w-20')} aria-hidden="true">
          <span className="text-caption font-medium text-secondary">{month}</span>
          <span className={cn('font-serif text-display-sm leading-none text-ink tabular-nums', size === 'lg' ? 'sm:text-display sm:leading-none' : 'sm:text-[64px] sm:leading-none')}>{day}</span>
          <span className="mt-1 text-caption text-secondary">{weekday}</span>
        </div>
        <div className="flex min-w-0 flex-1 flex-col">
          {status && <div className="mb-3 flex flex-wrap items-center gap-2">{status}</div>}
          <Title className={cn('font-medium text-ink [overflow-wrap:anywhere]', size === 'lg' ? 'text-2xl' : 'text-xl')}>
            {href ? <Link to={href} className="rounded-tag after:absolute after:inset-0 after:rounded-panel">{title}</Link> : title}
          </Title>
          <p className="mt-2 text-body text-secondary">
            <time dateTime={startsAt}><span className="sr-only">{weekday}, {month} {day}, </span>{formatTime(startsAt)} {tz}</time>
          </p>
          <p className="text-body text-secondary">{venue} · {city}</p>
          {lines && lines.length > 0 && (
            <ul className="mt-5 space-y-1 text-caption">
              {lines.map((l) => (
                <li key={l.label} className={cn('flex justify-between gap-4 text-secondary', l.strong && 'mt-2 border-t border-hairline pt-2 font-medium text-ink')}><span>{l.label}</span>{l.value && <span className="tabular-nums text-ink">{l.value}</span>}</li>
              ))}
            </ul>
          )}
          {serial && (
            <p className="mt-auto pt-6 font-mono text-meta text-muted">
              {serialLabel && <span className="mr-2 font-sans">{serialLabel}</span>}<span data-testid="reference" className="text-ink">{serial}</span>
            </p>
          )}
        </div>
      </div>
      <Perforation orientation="horizontal" className="md:hidden" />
      <Perforation orientation="vertical" className="hidden md:block" />
      <div className="flex flex-col items-center justify-center gap-3 px-6 py-6 text-center md:w-52 md:shrink-0 md:px-6 md:py-8">{stub}</div>
    </section>
  );
}

export function TicketSkeleton() {
  return (
    <div aria-hidden="true" className="relative flex h-80 flex-col rounded-panel border border-hairline bg-paper shadow-float md:flex-row">
      <div className="flex flex-1 gap-6 p-8"><div className="skeleton h-24 w-16" /><div className="flex-1 space-y-3"><div className="skeleton h-6 w-4/5" /><div className="skeleton h-4 w-3/5" /><div className="skeleton h-4 w-2/5" /></div></div>
      <Perforation orientation="vertical" className="hidden md:block" />
      <div className="hidden w-60 items-center justify-center md:flex"><div className="skeleton h-12 w-24" /></div>
    </div>
  );
}
