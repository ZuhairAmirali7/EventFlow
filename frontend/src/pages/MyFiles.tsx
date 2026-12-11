import { useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, FileText, Upload } from 'lucide-react';
import { api } from '@/lib/api';
import { useDocumentTitle } from '@/lib/hooks';
import { formatBytes, formatDateTime } from '@/lib/format';
import { Button } from '@/components/ui/Button';
import { EmptyState, ErrorState, PageHeader, Skeleton, errorMessage } from '@/components/ui/Feedback';
import { useToast } from '@/components/ui/Toast';

export default function MyFiles() {
  useDocumentTitle('My files');
  const qc = useQueryClient();
  const { toast } = useToast();
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const q = useQuery({ queryKey: ['my-files'], queryFn: () => api.listFiles() });
  const limit = q.data?.max_bytes ?? 0;

  const upload = useMutation({
    mutationFn: async (file: File) => {
      const ticket = await api.uploadUrl({ filename: file.name, size: file.size, content_type: file.type || 'application/octet-stream' });
      await api.putBlob(ticket, file);
    },
    onSuccess: () => { toast('File uploaded', 'success'); qc.invalidateQueries({ queryKey: ['my-files'] }); },
    onError: (e) => toast(`Upload failed: ${errorMessage(e)}`, 'error'),
  });

  const pick = (file: File | undefined) => {
    if (!file) return;
    if (limit && file.size > limit) { toast(`File too large (limit ${formatBytes(limit)})`, 'error'); return; }
    upload.mutate(file);
    if (input.current) input.current.value = '';
  };

  const download = async (blob: string) => {
    setBusy(blob);
    try { window.location.assign((await api.downloadUrl(blob)).url); }
    catch (e) { toast(`Download failed: ${errorMessage(e)}`, 'error'); }
    finally { setBusy(null); }
  };

  const items = q.data?.items ?? [];
  return (
    <div className="container-page max-w-4xl py-10">
      <PageHeader title="My files" description={limit ? `Private to you. Up to ${formatBytes(limit)} per file.` : 'Private to you.'}
        actions={<>
          <input ref={input} type="file" className="sr-only" aria-label="Choose a file to upload" onChange={(e) => pick(e.target.files?.[0])} />
          <Button loading={upload.isPending} onClick={() => input.current?.click()}><Upload className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />Upload file</Button>
        </>} />
      <div className="mt-6">
        {q.isPending ? <div className="space-y-3" aria-busy="true">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-14 w-full rounded-card" />)}</div>
          : q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} />
          : items.length === 0 ? <EmptyState icon={<FileText className="h-5 w-5" strokeWidth={1.5} aria-hidden="true" />} title="No files yet" description="Upload a file and it will show up here." />
          : <ul className="space-y-2">{items.map((f) => (
            <li key={f.blob} className="flex items-center gap-3 rounded-card border border-hairline bg-paper p-3 shadow-card">
              <FileText className="h-5 w-5 shrink-0 text-muted" strokeWidth={1.5} aria-hidden="true" />
              <div className="min-w-0 flex-1">
                <p className="truncate text-body font-medium text-ink">{f.name}</p>
                <p className="text-caption text-secondary tabular-nums">{formatBytes(f.size)}{f.last_modified ? ` · ${formatDateTime(new Date(f.last_modified).toISOString())}` : ''}</p>
              </div>
              <Button variant="secondary" size="sm" loading={busy === f.blob} onClick={() => download(f.blob)} aria-label={`Download ${f.name}`}><Download className="h-4 w-4" strokeWidth={1.5} aria-hidden="true" />Download</Button>
            </li>))}</ul>}
      </div>
    </div>
  );
}
