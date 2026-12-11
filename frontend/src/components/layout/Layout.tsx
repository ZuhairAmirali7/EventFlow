import { useEffect, useRef, useState } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { ChevronDown, LogOut, Menu, Ticket, X } from 'lucide-react';
import { useAuth } from '@/lib/auth';
import { useSystemInfo } from '@/lib/hooks';
import { cn } from '@/lib/cn';
import { Logo } from './Logo';
import { Button, LinkButton } from '@/components/ui/Button';

function navItems(role: string | undefined) {
  const items = [{ to: '/', label: 'Discover', end: true }];
  if (role) items.push({ to: '/me/bookings', label: 'My bookings', end: false }, { to: '/me/files', label: 'My files', end: false });
  if (role === 'organizer' || role === 'admin') items.push({ to: '/organizer', label: 'Organizer', end: false });
  if (role === 'admin') items.push({ to: '/admin/operations', label: 'Operations', end: false });
  return items;
}

const linkCls = ({ isActive }: { isActive: boolean }) =>
  cn('flex h-9 items-center rounded-control px-3 text-body font-medium transition-colors', isActive ? 'bg-accent-soft text-ink' : 'text-secondary hover:bg-raised hover:text-ink');

function UserMenu() {
  const { user, signOut } = useAuth();
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onDoc = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') { setOpen(false); ref.current?.querySelector('button')?.focus(); } };
    document.addEventListener('mousedown', onDoc); document.addEventListener('keydown', onKey);
    return () => { document.removeEventListener('mousedown', onDoc); document.removeEventListener('keydown', onKey); };
  }, [open]);
  if (!user) return null;
  return (
    <div className="relative" ref={ref}>
      <button type="button" aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen((o) => !o)}
        className="flex h-10 items-center gap-2 rounded-control px-2 text-body font-medium text-ink transition-colors hover:bg-raised">
        <span className="flex h-8 w-8 items-center justify-center rounded-full bg-accent-soft text-caption font-semibold text-ink" aria-hidden="true">{user.name.charAt(0).toUpperCase()}</span>
        <span className="hidden max-w-40 truncate lg:inline">{user.name}</span>
        <ChevronDown className="h-4 w-4 text-muted" strokeWidth={1.5} aria-hidden="true" />
      </button>
      {open && (
        <div role="menu" className="absolute right-0 z-40 mt-2 w-64 animate-pop rounded-card border border-hairline bg-paper p-1 shadow-float">
          <div className="px-3 py-2">
            <p className="truncate text-body font-medium text-ink">{user.name}</p>
            <p className="truncate text-caption text-secondary">{user.email}</p>
            <p className="mt-1 text-meta capitalize text-muted">{user.role}</p>
          </div>
          <div className="my-1 border-t border-hairline" />
          <Link role="menuitem" to="/me/bookings" onClick={() => setOpen(false)} className="flex h-9 items-center gap-2 rounded-control px-3 text-body text-ink transition-colors hover:bg-raised"><Ticket className="h-4 w-4 text-muted" strokeWidth={1.5} aria-hidden="true" />My bookings</Link>
          <button role="menuitem" type="button" onClick={() => { setOpen(false); signOut(); nav('/'); }} className="flex h-9 w-full items-center gap-2 rounded-control px-3 text-body text-ink transition-colors hover:bg-raised">
            <LogOut className="h-4 w-4 text-muted" strokeWidth={1.5} aria-hidden="true" />Sign out
          </button>
        </div>
      )}
    </div>
  );
}

function Header() {
  const { user } = useAuth();
  const loc = useLocation();
  const [sheet, setSheet] = useState(false);
  useEffect(() => { setSheet(false); }, [loc.pathname]);
  const items = navItems(user?.role);
  return (
    <header className="no-print sticky top-0 z-30 border-b border-hairline bg-bg">
      <div className="container-page flex h-16 items-center justify-between gap-4">
        <Link to="/" className="rounded-control" aria-label="EventFlow home"><Logo /></Link>
        <nav aria-label="Primary" className="hidden items-center gap-1 md:flex">
          {items.map((i) => <NavLink key={i.to} to={i.to} end={i.end} className={linkCls}>{i.label}</NavLink>)}
        </nav>
        <div className="flex items-center gap-2">
          {user ? <UserMenu /> : (
            <div className="hidden items-center gap-2 sm:flex">
              <LinkButton to="/login" variant="ghost" size="sm">Sign in</LinkButton>
              <LinkButton to="/register" size="sm">Create account</LinkButton>
            </div>
          )}
          <button type="button" className="flex h-10 w-10 items-center justify-center rounded-control text-ink transition-colors hover:bg-raised md:hidden" aria-label={sheet ? 'Close menu' : 'Open menu'} aria-expanded={sheet} aria-controls="mobile-menu" onClick={() => setSheet((s) => !s)}>
            {sheet ? <X className="h-5 w-5" strokeWidth={1.5} aria-hidden="true" /> : <Menu className="h-5 w-5" strokeWidth={1.5} aria-hidden="true" />}
          </button>
        </div>
      </div>
      {sheet && (
        <div id="mobile-menu" className="animate-fade border-t border-hairline bg-bg md:hidden">
          <nav aria-label="Mobile" className="container-page flex flex-col gap-1 py-3">
            {items.map((i) => <NavLink key={i.to} to={i.to} end={i.end} className={linkCls}>{i.label}</NavLink>)}
            {!user && (
              <div className="mt-2 flex gap-2">
                <LinkButton to="/login" variant="secondary" className="flex-1">Sign in</LinkButton>
                <LinkButton to="/register" className="flex-1">Create account</LinkButton>
              </div>
            )}
          </nav>
        </div>
      )}
    </header>
  );
}

function Footer({ flush }: { flush?: boolean }) {
  const { data } = useSystemInfo();
  return (
    <footer className={cn('no-print border-t border-hairline', flush ? '' : 'mt-20')}>
      <div className="container-page flex flex-col gap-2 py-6 text-caption text-secondary sm:flex-row sm:items-center sm:justify-between">
        <p>Demo project. Payments are simulated and no real money moves</p>
        <p className="font-mono text-meta text-muted">EventFlow {data ? `v${data.version}` : ''}</p>
      </div>
    </footer>
  );
}

export function Layout() {
  const loc = useLocation();
  const mainRef = useRef<HTMLElement>(null);
  const first = useRef(true);
  useEffect(() => {
    if (first.current) { first.current = false; return; }
    window.scrollTo(0, 0);
    mainRef.current?.focus({ preventScroll: true });
  }, [loc.pathname]);
  // The organizer shell animates its own content, so the sidebar stays put while pages change.
  const inOrganizer = loc.pathname.startsWith('/organizer');
  return (
    <div className="flex min-h-screen flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-control focus:bg-paper focus:px-4 focus:py-2 focus:shadow-float">Skip to content</a>
      <Header />
      <main id="main" ref={mainRef} tabIndex={-1} className="flex-1 outline-none">
        <div key={inOrganizer ? '/organizer' : loc.pathname} className={inOrganizer ? undefined : 'animate-enter'}><Outlet /></div>
      </main>
      <Footer flush={inOrganizer} />
    </div>
  );
}

export { Button };
