import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi } from 'vitest';
import { AuthProvider, RequireRole } from '@/lib/auth';
import { tokenStore } from '@/lib/api';
import { jsonResponse } from './helpers';

function Where() { const l = useLocation(); return <p data-testid="loc">{l.pathname + l.search}</p>; }
function setup(route: string) {
  return render(
    <QueryClientProvider client={new QueryClient()}><MemoryRouter initialEntries={[route]}><AuthProvider>
      <Routes>
        <Route path="/" element={<><p>home</p><Where /></>} />
        <Route path="/login" element={<Where />} />
        <Route path="/organizer" element={<RequireRole roles={['organizer', 'admin']}><p>organizer area</p></RequireRole>} />
      </Routes>
    </AuthProvider></MemoryRouter></QueryClientProvider>,
  );
}
afterEach(() => vi.unstubAllGlobals());

describe('RequireRole', () => {
  it('redirects anonymous users to /login?next=', async () => {
    setup('/organizer');
    await waitFor(() => expect(screen.getByTestId('loc')).toHaveTextContent('/login'));
    expect(screen.getByTestId('loc').textContent).toBe('/login?next=%2Forganizer');
  });
  it('redirects an attendee away from organizer routes', async () => {
    tokenStore.set('t');
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ id: 3, email: 'a@x.y', name: 'A', role: 'attendee' })));
    setup('/organizer');
    await waitFor(() => expect(screen.getByText('home')).toBeInTheDocument());
    expect(screen.queryByText('organizer area')).not.toBeInTheDocument();
  });
  it('lets an organizer in', async () => {
    tokenStore.set('t');
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ id: 2, email: 'o@x.y', name: 'O', role: 'organizer' })));
    setup('/organizer');
    expect(await screen.findByText('organizer area')).toBeInTheDocument();
  });
});
