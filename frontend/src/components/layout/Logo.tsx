/** Flat ticket glyph: a rounded rectangle with a notch on each side, solid accent. */
export function LogoMark({ className = 'h-5 w-7' }: { className?: string }) {
  return (
    <svg viewBox="0 0 28 20" className={className} aria-hidden="true">
      <path fill="#c2410c" d="M4 0H24a4 4 0 0 1 4 4V7a3 3 0 0 0 0 6V16a4 4 0 0 1-4 4H4a4 4 0 0 1-4-4V13a3 3 0 0 0 0-6V4a4 4 0 0 1 4-4Z" />
    </svg>
  );
}

export function Logo({ className = '' }: { className?: string }) {
  return (
    <span className={`inline-flex items-center gap-2 ${className}`}>
      <LogoMark />
      <span className="text-lg font-semibold leading-none text-ink">EventFlow</span>
    </span>
  );
}
