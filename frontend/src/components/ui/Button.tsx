import { forwardRef, type ButtonHTMLAttributes } from 'react';
import { Link, type LinkProps } from 'react-router-dom';
import { Loader2 } from 'lucide-react';
import { cn } from '@/lib/cn';

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger';
type Size = 'sm' | 'md' | 'lg';

const variants: Record<Variant, string> = {
  primary: 'bg-accent text-white hover:bg-accent-hover disabled:bg-raised disabled:text-muted',
  secondary: 'border border-line bg-paper text-ink hover:bg-raised disabled:border-hairline disabled:text-muted disabled:hover:bg-paper',
  ghost: 'text-secondary hover:bg-raised hover:text-ink disabled:text-muted disabled:hover:bg-transparent',
  danger: 'border border-negative/40 bg-paper text-negative hover:bg-negative-soft disabled:border-hairline disabled:text-muted disabled:hover:bg-paper',
};
const sizes: Record<Size, string> = {
  sm: 'h-8 gap-1.5 px-3 text-caption',
  md: 'h-10 gap-2 px-4 text-body',
  lg: 'h-12 gap-2 px-5 text-body',
};
export function buttonClasses(variant: Variant = 'primary', size: Size = 'md', extra?: string) {
  return cn(
    'inline-flex select-none [&>svg]:shrink-0 items-center justify-center whitespace-nowrap rounded-control font-medium transition-[color,background-color,border-color,transform] active:scale-[0.98] disabled:cursor-not-allowed disabled:active:scale-100',
    variants[variant], sizes[size], extra,
  );
}

interface Props extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant; size?: Size; loading?: boolean;
}
export const Button = forwardRef<HTMLButtonElement, Props>(function Button(
  { variant = 'primary', size = 'md', loading, disabled, className, children, type = 'button', ...rest }, ref,
) {
  return (
    <button ref={ref} type={type} disabled={disabled || loading} aria-busy={loading || undefined}
      className={buttonClasses(variant, size, className)} {...rest}>
      {loading && <Loader2 className="h-4 w-4 animate-spin" strokeWidth={1.5} aria-hidden="true" />}
      {children}
    </button>
  );
});

export function LinkButton({ variant = 'primary', size = 'md', className, ...rest }: LinkProps & { variant?: Variant; size?: Size }) {
  return <Link className={buttonClasses(variant, size, className)} {...rest} />;
}
