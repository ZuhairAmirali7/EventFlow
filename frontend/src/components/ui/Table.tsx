import type { ReactNode } from 'react';
import { cn } from '@/lib/cn';

export interface Column<T> {
  key: string; header: string; cell: (row: T) => ReactNode; className?: string; hideOnCard?: boolean;
}

const headerCls = (c?: string) => c?.split(' ').filter((x) => /^(text-(left|right|center)|w-)/.test(x)).join(' ');

/** Table on md+, stacked cards on mobile. */
export function DataTable<T>({ columns, rows, rowKey, caption, onRowClick }: {
  columns: Column<T>[]; rows: T[]; rowKey: (r: T) => string | number; caption: string; onRowClick?: (r: T) => void;
}) {
  return (
    <>
      <div className="card hidden overflow-x-auto md:block">
        <table className="min-w-full text-body">
          <caption className="sr-only">{caption}</caption>
          <thead>
            <tr className="border-b border-hairline">{columns.map((c) => <th key={c.key} scope="col" className={cn('h-11 px-4 text-left text-caption font-medium text-secondary', headerCls(c.className))}>{c.header}</th>)}</tr>
          </thead>
          <tbody className="divide-y divide-hairline">
            {rows.map((r) => (
              <tr key={rowKey(r)} className={cn('h-11 transition-colors hover:bg-raised', onRowClick && 'cursor-pointer')} onClick={onRowClick ? () => onRowClick(r) : undefined}>
                {columns.map((c) => <td key={c.key} className={cn('px-4 py-2 align-middle text-ink', c.className)}>{c.cell(r)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul className="space-y-3 md:hidden" aria-label={caption}>
        {rows.map((r) => (
          <li key={rowKey(r)} className="card p-4" onClick={onRowClick ? () => onRowClick(r) : undefined}>
            <dl className="space-y-2">
              {columns.filter((c) => !c.hideOnCard).map((c) => (
                <div key={c.key} className="flex items-start justify-between gap-4 text-caption">
                  <dt className="shrink-0 text-muted">{c.header}</dt>
                  <dd className={cn('text-right text-ink', c.className)}>{c.cell(r)}</dd>
                </div>
              ))}
            </dl>
          </li>
        ))}
      </ul>
    </>
  );
}
