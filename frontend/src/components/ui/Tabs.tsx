import { useRef, type KeyboardEvent } from 'react';
import { cn } from '@/lib/cn';

export interface TabItem { id: string; label: string; count?: number }

export function Tabs({ tabs, value, onChange, label }: { tabs: TabItem[]; value: string; onChange: (id: string) => void; label: string }) {
  const refs = useRef<Record<string, HTMLButtonElement | null>>({});
  const onKey = (e: KeyboardEvent) => {
    const i = tabs.findIndex((t) => t.id === value);
    let n: number;
    if (e.key === 'ArrowRight') n = (i + 1) % tabs.length;
    else if (e.key === 'ArrowLeft') n = (i - 1 + tabs.length) % tabs.length;
    else if (e.key === 'Home') n = 0;
    else if (e.key === 'End') n = tabs.length - 1;
    else return;
    e.preventDefault();
    onChange(tabs[n].id);
    refs.current[tabs[n].id]?.focus();
  };
  return (
    <div role="tablist" aria-label={label} onKeyDown={onKey} className="flex gap-1 border-b border-hairline">
      {tabs.map((t) => {
        const active = t.id === value;
        return (
          <button key={t.id} ref={(el) => { refs.current[t.id] = el; }} role="tab" id={`tab-${t.id}`} aria-selected={active}
            aria-controls={`panel-${t.id}`} tabIndex={active ? 0 : -1} onClick={() => onChange(t.id)}
            className={cn('-mb-px h-11 border-b-2 px-4 text-body font-medium transition-colors',
              active ? 'border-accent text-ink' : 'border-transparent text-secondary hover:text-ink')}>
            {t.label}{t.count !== undefined && <span className="ml-2 font-mono text-meta text-muted">{t.count}</span>}
          </button>
        );
      })}
    </div>
  );
}
