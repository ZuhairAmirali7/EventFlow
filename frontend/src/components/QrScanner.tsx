import { useEffect, useId, useState } from 'react';

/** Camera scanner. html5-qrcode is imported lazily so it is only fetched when the camera is opened. */
export default function QrScanner({ onScan, onError }: { onScan: (text: string) => void; onError: (msg: string) => void }) {
  const id = useId().replace(/:/g, '');
  const [ready, setReady] = useState(false);
  useEffect(() => {
    let stopped = false;
    let scanner: { stop: () => Promise<void>; clear: () => void; isScanning?: boolean } | null = null;
    (async () => {
      try {
        const { Html5Qrcode } = await import('html5-qrcode');
        if (stopped) return;
        const s = new Html5Qrcode(id);
        scanner = s as unknown as typeof scanner;
        await s.start({ facingMode: 'environment' }, { fps: 10, qrbox: { width: 240, height: 240 } }, (text) => onScan(text), () => undefined);
        if (!stopped) setReady(true);
      } catch {
        onError('Could not access the camera. Enter the token manually instead.');
      }
    })();
    return () => {
      stopped = true;
      if (scanner) { void scanner.stop().then(() => scanner?.clear()).catch(() => undefined); }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);
  return (
    <div>
      <div id={id} className="mx-auto aspect-square w-full max-w-sm overflow-hidden rounded-panel bg-door-card" />
      {!ready && <p className="mt-2 text-center text-caption text-door-muted">Starting camera…</p>}
    </div>
  );
}
