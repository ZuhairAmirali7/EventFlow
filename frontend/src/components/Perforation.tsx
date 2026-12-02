import { cn } from '@/lib/cn';

const RING = 'inset 0 0 0 1px rgb(31 27 22 / 0.09)';

/**
 * The signature: a dashed tear line with two punched half-circle notches at its ends.
 * The notches are filled with the page background, so the parent must span edge to edge
 * of the card it tears (horizontal: full width, vertical: full height).
 */
export function Perforation({ orientation = 'horizontal', className }: { orientation?: 'horizontal' | 'vertical'; className?: string }) {
  const h = orientation === 'horizontal';
  // A 16px circle centred on the card's outer edge; the wrapper clips it to the inside half plus the 1px border.
  const circle = 'perf-notch absolute rounded-full bg-bg';
  const clip = 'absolute overflow-hidden';
  const wrap = (side: 'start' | 'end') => h
    ? { [side === 'start' ? 'left' : 'right']: -1, top: 0, width: 9, height: 16 }
    : { [side === 'start' ? 'top' : 'bottom']: -1, left: 0, width: 16, height: 9 };
  const pos = (side: 'start' | 'end') => h
    ? { [side === 'start' ? 'left' : 'right']: -7, top: 0, width: 16, height: 16, boxShadow: RING }
    : { [side === 'start' ? 'top' : 'bottom']: -7, left: 0, width: 16, height: 16, boxShadow: RING };
  return (
    <div aria-hidden="true" data-perforation={orientation} className={cn('relative shrink-0', h ? 'h-4 w-full' : 'w-4 self-stretch', className)}>
      <div className={cn('absolute border-dashed border-ink/25', h ? 'inset-x-5 top-1/2 border-t' : 'inset-y-5 left-1/2 border-l')} />
      {(['start', 'end'] as const).map((side) => (
        <span key={side} className={clip} style={wrap(side)}><span className={circle} style={pos(side)} /></span>
      ))}
    </div>
  );
}
