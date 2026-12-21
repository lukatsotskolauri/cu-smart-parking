import { Html5Qrcode, Html5QrcodeSupportedFormats } from 'html5-qrcode';
import { useEffect, useEffectEvent, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { LoadingState } from './States';
import { SECONDARY_BUTTON } from './buttons';

/** The frame to hold the code in: most of the picture. */
const frame = (width: number, height: number) => {
  const size = Math.max(50, Math.floor(Math.min(width, height) * 0.75));
  return { width: size, height: size };
};

let views = 0;

/** Shows the back camera and reports the first QR code it sees. */
export function QrCamera({ onScan }: { onScan: (code: string) => void }) {
  const { t } = useTranslation();
  const [state, setState] = useState<'starting' | 'on' | 'failed'>('starting');
  const [attempt, setAttempt] = useState(0);
  const container = useRef<HTMLDivElement>(null);
  const report = useEffectEvent(onScan);

  useEffect(() => {
    // The library fills an element it finds by id. Every start gets its own one, so a camera
    // that is still closing cannot disturb the next.
    const view = document.createElement('div');
    views += 1;
    view.id = `qr-camera-${views}`;
    container.current?.append(view);
    const scanner = new Html5Qrcode(view.id, {
      verbose: false,
      formatsToSupport: [Html5QrcodeSupportedFormats.QR_CODE],
    });
    let isDone = false;
    const onCode = (code: string) => {
      if (isDone) return;
      isDone = true;
      report(code);
    };
    const started = scanner
      .start({ facingMode: 'environment' }, { fps: 10, qrbox: frame }, onCode, undefined)
      .then(
        () => {
          if (!isDone) setState('on');
          return true;
        },
        () => {
          // No camera, no permission, or a page without https.
          if (!isDone) setState('failed');
          return false;
        },
      );
    return () => {
      isDone = true;
      void started
        .then((isRunning) => (isRunning ? scanner.stop() : undefined))
        .catch(() => undefined)
        .finally(() => view.remove());
    };
  }, [attempt]);

  const retry = () => {
    setState('starting');
    setAttempt(attempt + 1);
  };
  return (
    <div className="grid gap-3">
      {state === 'starting' && <LoadingState />}
      {state === 'failed' && (
        <div className="grid justify-items-center gap-3 py-6 text-center">
          <p role="alert" className="max-w-md font-semibold text-danger">
            {t('scan.noCamera')}
          </p>
          <button type="button" onClick={retry} className={SECONDARY_BUTTON}>
            {t('common.retry')}
          </button>
        </div>
      )}
      <div ref={container} className="mx-auto w-full max-w-md overflow-hidden rounded-lg" />
      {state === 'on' && <p className="text-center text-sm">{t('scan.hint')}</p>}
    </div>
  );
}
