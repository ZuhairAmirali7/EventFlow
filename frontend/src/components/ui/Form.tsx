import { forwardRef, useId, type InputHTMLAttributes, type SelectHTMLAttributes, type TextareaHTMLAttributes, type ReactNode } from 'react';
import { ChevronDown } from 'lucide-react';
import { cn } from '@/lib/cn';

const control = 'block w-full rounded-control border bg-raised px-3 text-body text-ink placeholder:text-muted transition-colors focus:bg-paper disabled:text-muted disabled:opacity-70';
const ok = 'border-line hover:border-secondary/60';
const bad = 'border-negative';

interface FieldProps { label: string; error?: string | null; hint?: string; hideLabel?: boolean }

function Field({ id, label, error, hint, hideLabel, children }: FieldProps & { id: string; children: ReactNode }) {
  return (
    <div>
      <label htmlFor={id} className={cn('mb-1 block text-caption font-medium text-secondary', hideLabel && 'sr-only')}>{label}</label>
      {children}
      {hint && !error && <p id={`${id}-hint`} className="mt-1 text-meta text-muted">{hint}</p>}
      {error && <p id={`${id}-err`} role="alert" className="mt-1 text-meta font-medium text-negative">{error}</p>}
    </div>
  );
}
const describe = (id: string, error?: string | null, hint?: string) => (error ? `${id}-err` : hint ? `${id}-hint` : undefined);

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement> & FieldProps>(function Input(
  { label, error, hint, hideLabel, className, id, ...rest }, ref,
) {
  const auto = useId(); const fid = id ?? auto;
  return (
    <Field id={fid} label={label} error={error} hint={hint} hideLabel={hideLabel}>
      <input ref={ref} id={fid} aria-invalid={!!error || undefined} aria-describedby={describe(fid, error, hint)}
        className={cn(control, 'h-10', error ? bad : ok, className)} {...rest} />
    </Field>
  );
});

export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement> & FieldProps>(function Select(
  { label, error, hint, hideLabel, className, id, children, ...rest }, ref,
) {
  const auto = useId(); const fid = id ?? auto;
  return (
    <Field id={fid} label={label} error={error} hint={hint} hideLabel={hideLabel}>
      <div className="relative">
        <select ref={ref} id={fid} aria-invalid={!!error || undefined} aria-describedby={describe(fid, error, hint)}
          className={cn(control, 'h-10 appearance-none pr-9', error ? bad : ok, className)} {...rest}>{children}</select>
        <ChevronDown className="pointer-events-none absolute right-3 inset-y-0 my-auto h-4 w-4 text-muted" strokeWidth={1.5} aria-hidden="true" />
      </div>
    </Field>
  );
});

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaHTMLAttributes<HTMLTextAreaElement> & FieldProps>(function Textarea(
  { label, error, hint, hideLabel, className, id, ...rest }, ref,
) {
  const auto = useId(); const fid = id ?? auto;
  return (
    <Field id={fid} label={label} error={error} hint={hint} hideLabel={hideLabel}>
      <textarea ref={ref} id={fid} aria-invalid={!!error || undefined} aria-describedby={describe(fid, error, hint)}
        className={cn(control, 'py-2', error ? bad : ok, className)} {...rest} />
    </Field>
  );
});
