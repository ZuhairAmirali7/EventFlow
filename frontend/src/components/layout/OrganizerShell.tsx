import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { Activity, CalendarDays, LayoutDashboard, ScanLine, Ticket } from 'lucide-react';
import { cn } from '@/lib/cn';

const items = [
  { to: '/organizer', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/organizer/events', label: 'Events', icon: CalendarDays, end: false },
  { to: '/organizer/bookings', label: 'Bookings', icon: Ticket, end: false },
  { to: '/organizer/check-in', label: 'Check-in', icon: ScanLine, end: false },
  { to: '/organizer/activity', label: 'Activity', icon: Activity, end: false },
];

export function OrganizerShell() {
  const loc = useLocation();
  // Check-in is used at a door at night: its content area switches to the dark door-mode palette.
  const door = loc.pathname.startsWith('/organizer/check-in');
  return (
    <div className="lg:grid lg:grid-cols-[248px_1fr]">
      <aside className="no-print hidden border-r border-hairline bg-sidebar lg:block">
        <nav aria-label="Organizer" className="sticky top-16 px-3 pb-6 pt-6">
          <p className="px-3 pb-2 text-caption font-medium text-muted">Organizer</p>
          <ul className="space-y-0.5">
            {items.map(({ to, label, icon: Icon, end }) => (
              <li key={to}>
                <NavLink to={to} end={end}
                  className={({ isActive }) => cn('flex h-9 items-center gap-3 rounded-control px-3 text-body font-medium transition-colors', isActive ? 'bg-accent-soft text-ink' : 'text-secondary hover:bg-raised hover:text-ink')}>
                  <Icon className="h-4 w-4 shrink-0" strokeWidth={1.5} aria-hidden="true" />{label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
      </aside>
      <nav aria-label="Organizer sections" className="no-print overflow-x-auto border-b border-hairline bg-sidebar px-4 sm:px-6 lg:hidden">
        <ul className="flex min-w-max gap-1">
          {items.map(({ to, label, end }) => (
            <li key={to}>
              <NavLink to={to} end={end}
                className={({ isActive }) => cn('-mb-px flex h-11 items-center border-b-2 px-3 text-body font-medium transition-colors', isActive ? 'border-accent text-ink' : 'border-transparent text-secondary hover:text-ink')}>
                {label}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <div className={cn('min-w-0 min-h-[calc(100vh-4rem)]', door && 'door-mode bg-door-bg text-door-ink')}>
        <div key={loc.pathname} className="mx-auto w-full max-w-6xl animate-enter px-4 py-6 sm:px-6 lg:px-8 lg:py-8"><Outlet /></div>
      </div>
    </div>
  );
}
