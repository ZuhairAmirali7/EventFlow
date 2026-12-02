import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import { api, tokenStore } from './api';
import type { AuthResponse, Role, User } from './types';
import { Skeleton } from '@/components/ui/Feedback';

interface AuthCtx {
  user: User | null; loading: boolean;
  signIn: (r: AuthResponse) => void; signOut: () => void;
}
const Ctx = createContext<AuthCtx>({ user: null, loading: false, signIn: () => undefined, signOut: () => undefined });
export const useAuth = () => useContext(Ctx);

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState<boolean>(() => !!tokenStore.get());

  useEffect(() => {
    if (!tokenStore.get()) { setLoading(false); return; }
    let live = true;
    api.me().then((u) => { if (live) setUser(u); })
      .catch(() => { if (live) setUser(null); })
      .finally(() => { if (live) setLoading(false); });
    return () => { live = false; };
  }, []);

  const signIn = useCallback((r: AuthResponse) => { tokenStore.set(r.access_token); setUser(r.user); qc.clear(); }, [qc]);
  const signOut = useCallback(() => { tokenStore.clear(); setUser(null); qc.clear(); }, [qc]);
  const value = useMemo(() => ({ user, loading, signIn, signOut }), [user, loading, signIn, signOut]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function homeFor(role: Role): string {
  return role === 'admin' ? '/admin/operations' : role === 'organizer' ? '/organizer' : '/';
}

/** Route guard: requires login, and optionally one of the given roles. */
export function RequireRole({ roles, children }: { roles?: Role[]; children: ReactNode }) {
  const { user, loading } = useAuth();
  const loc = useLocation();
  if (loading) {
    return <div className="container-page py-10" aria-busy="true"><Skeleton className="h-8 w-64" /><Skeleton className="mt-6 h-40 w-full" /></div>;
  }
  if (!user) return <Navigate to={`/login?next=${encodeURIComponent(loc.pathname + loc.search)}`} replace />;
  if (roles && !roles.includes(user.role)) return <Navigate to="/" replace state={{ forbidden: true }} />;
  return <>{children}</>;
}
