import { useState, type FormEvent } from 'react';
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom';
import { Info } from 'lucide-react';
import { api, ApiError } from '@/lib/api';
import { homeFor, useAuth } from '@/lib/auth';
import { useDocumentTitle } from '@/lib/hooks';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Form';

function safeNext(next: string | null): string | null {
  return next && next.startsWith('/') && !next.startsWith('//') ? next : null;
}

function AuthShell({ title, subtitle, children, footer }: { title: string; subtitle: string; children: React.ReactNode; footer: React.ReactNode }) {
  return (
    <div className="container-page flex justify-center py-12 sm:py-20">
      <div className="w-full max-w-md">
        <div className="mb-8">
          <h1 className="font-serif text-title-sm font-normal text-ink sm:text-title">{title}</h1>
          <p className="mt-2 text-body text-secondary">{subtitle}</p>
        </div>
        <div className="card p-6">{children}</div>
        <p className="mt-6 text-caption text-secondary">{footer}</p>
      </div>
    </div>
  );
}

function useAuthSubmit(kind: 'login' | 'register') {
  const { signIn } = useAuth();
  const nav = useNavigate();
  const [params] = useSearchParams();
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const run = async (body: { email: string; password: string; name?: string }) => {
    setBusy(true); setError(null); setFieldErrors({});
    try {
      const res = kind === 'login' ? await api.login(body) : await api.register({ ...body, name: body.name ?? '' });
      signIn(res);
      nav(safeNext(params.get('next')) ?? homeFor(res.user.role), { replace: true });
    } catch (e) {
      if (e instanceof ApiError) {
        if (e.status === 429) setError('Too many attempts. Please wait a minute and try again');
        else if (e.status === 401) setError('Incorrect email or password');
        else setError(e.message);
        const fields = (e.details as { fields?: Record<string, string> }).fields;
        if (fields) setFieldErrors(fields);
      } else setError('Something went wrong. Please try again');
    } finally { setBusy(false); }
  };
  return { run, error, fieldErrors, busy };
}

export function Login() {
  useDocumentTitle('Sign in');
  const { user } = useAuth();
  const [params] = useSearchParams();
  const { run, error, busy } = useAuthSubmit('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  if (user) return <Navigate to={safeNext(params.get('next')) ?? homeFor(user.role)} replace />;
  const submit = (e: FormEvent) => { e.preventDefault(); void run({ email: email.trim(), password }); };
  const next = params.get('next');
  return (
    <AuthShell title="Sign in" subtitle="See your tickets and manage your bookings"
      footer={<>New to EventFlow? <Link className="link" to={`/register${next ? `?next=${encodeURIComponent(next)}` : ''}`}>Create an account</Link></>}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        {error && <div role="alert" className="rounded-control border border-negative/25 bg-negative-soft px-3 py-2 text-caption text-ink">{error}</div>}
        <Input label="Email" type="email" autoComplete="email" required autoFocus value={email} onChange={(e) => setEmail(e.target.value)} />
        <Input label="Password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        <Button type="submit" className="w-full" loading={busy} disabled={!email || !password}>Sign in</Button>
      </form>
      <p className="mt-5 flex items-start gap-2 border-t border-hairline pt-4 text-meta text-muted"><Info className="mt-0.5 h-4 w-4 shrink-0" strokeWidth={1.5} aria-hidden="true" />
        Demo accounts exist for attendee, organizer and admin roles (for example attendee@eventflow.demo). Ask your project lead for the demo password.</p>
    </AuthShell>
  );
}

export function Register() {
  useDocumentTitle('Create account');
  const { user } = useAuth();
  const [params] = useSearchParams();
  const { run, error, busy } = useAuthSubmit('register');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [touched, setTouched] = useState(false);
  if (user) return <Navigate to={safeNext(params.get('next')) ?? homeFor(user.role)} replace />;
  const pwErr = touched && password.length < 8 ? 'Use at least 8 characters' : undefined;
  const submit = (e: FormEvent) => {
    e.preventDefault(); setTouched(true);
    if (password.length < 8 || !name.trim() || !email.trim()) return;
    void run({ email: email.trim(), password, name: name.trim() });
  };
  const next = params.get('next');
  return (
    <AuthShell title="Create account" subtitle="Reserve seats and keep your tickets in one place"
      footer={<>Already registered? <Link className="link" to={`/login${next ? `?next=${encodeURIComponent(next)}` : ''}`}>Sign in</Link></>}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        {error && <div role="alert" className="rounded-control border border-negative/25 bg-negative-soft px-3 py-2 text-caption text-ink">{error}</div>}
        <Input label="Full name" autoComplete="name" required autoFocus value={name} onChange={(e) => setName(e.target.value)} error={touched && !name.trim() ? 'Please enter your name' : undefined} />
        <Input label="Email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} error={touched && !email.trim() ? 'Please enter your email' : undefined} />
        <Input label="Password" type="password" autoComplete="new-password" required value={password} onChange={(e) => setPassword(e.target.value)} hint="At least 8 characters" error={pwErr} />
        <Button type="submit" className="w-full" loading={busy}>Create account</Button>
      </form>
      <p className="mt-5 border-t border-hairline pt-4 text-meta text-muted">New accounts are attendee accounts. Demo project, so payments are simulated</p>
    </AuthShell>
  );
}
