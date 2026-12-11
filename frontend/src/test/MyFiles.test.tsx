import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import MyFiles from '@/pages/MyFiles';
import { api, ApiError } from '@/lib/api';
import { jsonResponse, renderApp } from './helpers';

const fetchMock = vi.fn();
beforeEach(() => { fetchMock.mockReset(); vi.stubGlobal('fetch', fetchMock); });
afterEach(() => vi.unstubAllGlobals());

const list = (items: unknown[] = []) => jsonResponse({ items, max_bytes: 1000 });

describe('My files', () => {
  it('shows an empty state', async () => {
    fetchMock.mockResolvedValue(list());
    renderApp(<MyFiles />);
    expect(await screen.findByText('No files yet')).toBeInTheDocument();
  });

  it('lists files with size', async () => {
    fetchMock.mockResolvedValue(list([{ blob: 'u1/aaaa1111-report.pdf', name: 'report.pdf', size: 2048, last_modified: 'Fri, 11 Dec 2026 10:00:00 GMT' }]));
    renderApp(<MyFiles />);
    expect(await screen.findByText('report.pdf')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Download report.pdf' })).toBeInTheDocument();
  });

  it('rejects an oversized file before asking the server for a URL', async () => {
    fetchMock.mockResolvedValue(list());
    renderApp(<MyFiles />);
    await screen.findByText('No files yet');
    const big = new File([new Uint8Array(2000)], 'big.bin');
    await userEvent.upload(screen.getByLabelText('Choose a file to upload'), big);
    expect(await screen.findByText(/File too large/)).toBeInTheDocument();
    expect(fetchMock.mock.calls.some((c) => String(c[0]).includes('upload-url'))).toBe(false);
  });

  it('gets a SAS URL then PUTs the bytes straight to blob storage', async () => {
    fetchMock.mockImplementation(async (url: string, init?: RequestInit) => {
      if (url === '/api/files/upload-url') return jsonResponse({ blob: 'u1/x-a.txt', upload_url: 'https://st.blob.core.windows.net/uploads/u1/x-a.txt?sig=1', expires_in: 600, headers: { 'x-ms-blob-type': 'BlockBlob' } }, 201);
      if (String(url).startsWith('https://st.blob')) { expect(init?.method).toBe('PUT'); return new Response(null, { status: 201 }); }
      return list();
    });
    renderApp(<MyFiles />);
    await screen.findByText('No files yet');
    await userEvent.upload(screen.getByLabelText('Choose a file to upload'), new File(['hi'], 'a.txt', { type: 'text/plain' }));
    expect(await screen.findByText('File uploaded')).toBeInTheDocument();
    const put = fetchMock.mock.calls.find((c) => String(c[0]).startsWith('https://st.blob'))!;
    expect((put[1] as RequestInit).headers).toMatchObject({ 'x-ms-blob-type': 'BlockBlob' });
    expect((put[1] as RequestInit).headers).not.toHaveProperty('Authorization'); // SAS only, never our bearer token
  });
});

describe('api.putBlob', () => {
  it('turns a storage rejection into an ApiError', async () => {
    fetchMock.mockResolvedValue(new Response(null, { status: 403 }));
    const err = await api.putBlob({ blob: 'b', upload_url: 'https://x/y?sig=1', expires_in: 1, headers: {} }, new File(['x'], 'x')).catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 403, code: 'UPLOAD_FAILED' });
  });
});
