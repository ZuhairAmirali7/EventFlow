import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from 'react';
import { AlertCircle, CheckCircle2, Info, X } from 'lucide-react';
import { cn } from '@/lib/cn';

type Kind = 'success' | 'error' | 'info';
interface Toast { id: number; kind: Kind; message: string }
interface Ctx { toast: (message: string, kind?: Kind) => void }

const ToastCtx = createContext<Ctx>({ toast: () => undefined });
export const useToast = () => useContext(ToastCtx);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([]);
  const idRef = useRef(0);
  const dismiss = useCallback((id: number) => setItems((l) => l.filter((t) => t.id !== id)), []);
  const toast = useCallback((message: string, kind: Kind = 'success') => {
    const id = ++idRef.current;
    setItems((l) => [...l, { id, kind, message }]);
    setTimeout(() => dismiss(id), kind === 'error' ? 7000 : 4500);
  }, [dismiss]);
  const value = useMemo(() => ({ toast }), [toast]);
  const icon = { success: CheckCircle2, error: AlertCircle, info: Info };
  return (
    <ToastCtx.Provider value={value}>
      {children}
      <div aria-live="polite" aria-atomic="false" role="status" className="no-print pointer-events-none fixed inset-x-0 bottom-4 z-[60] flex flex-col items-center gap-2 px-4 sm:items-end sm:px-6">
        {items.map((t) => {
          const Icon = icon[t.kind];
          return (
            <div key={t.id} className={cn('pointer-events-auto flex w-full max-w-sm animate-pop items-start gap-3 rounded-card border bg-paper p-3 shadow-float',
              'border-hairline')}>
              <Icon strokeWidth={1.5} className={cn('mt-0.5 h-4 w-4 shrink-0', t.kind === 'error' ? 'text-negative' : t.kind === 'success' ? 'text-positive' : 'text-secondary')} aria-hidden="true" />
              <p className="flex-1 text-caption text-ink">{t.message}</p>
              <button type="button" onClick={() => dismiss(t.id)} aria-label="Dismiss notification" className="rounded-tag p-0.5 text-muted transition-colors hover:text-ink">
                <X className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />
              </button>
            </div>
          );
        })}
      </div>
    </ToastCtx.Provider>
  );
}
