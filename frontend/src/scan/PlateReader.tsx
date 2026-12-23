import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';
import { useBookingBusy } from '../api/bookings';
import {
  fetchSamplePlate,
  useRecognizePlate,
  useVisionStatus,
  type PlateResult,
} from '../api/vision';
import { CountUp } from '../components/CountUp';
import { Icon } from '../components/Icon';
import { Illustration } from '../components/Illustration';
import { ErrorState, LoadingState } from '../components/States';
import { SuccessCheck } from '../components/SuccessCheck';
import { AiExplanation, SimulatedBadge } from '../components/badges';
import { PRIMARY_BUTTON, SECONDARY_BUTTON } from '../components/buttons';

const percent = (share: number) => `${Math.round(share * 100)}%`;

/** A photo of the plate, from the camera on phones or from the gallery, checks in the car. */
export function PlateReader() {
  const { t } = useTranslation();
  const recognize = useRecognizePlate();
  const isBusy = useBookingBusy();
  const status = useVisionStatus();
  const [photo, setPhoto] = useState<string | null>(null);
  const camera = useRef<HTMLInputElement>(null);
  const gallery = useRef<HTMLInputElement>(null);

  // The preview lives as long as it is shown.
  useEffect(() => () => void (photo && URL.revokeObjectURL(photo)), [photo]);

  const send = (file: Blob | undefined) => {
    if (!file) return;
    setPhoto(URL.createObjectURL(file));
    recognize.mutate(file);
  };
  const trySample = async () => send(await fetchSamplePlate());
  const reset = () => {
    recognize.reset();
    setPhoto(null);
  };

  const open = (input: HTMLInputElement | null) => input?.click();
  const fileInput = (ref: React.RefObject<HTMLInputElement | null>, capture: boolean) => (
    <input
      ref={ref}
      type="file"
      accept="image/*"
      capture={capture ? 'environment' : undefined}
      className="hidden"
      tabIndex={-1}
      aria-hidden="true"
      onChange={(e) => {
        send(e.target.files?.[0]);
        e.target.value = ''; // the same photo again is a new choice
      }}
    />
  );

  return (
    <div className="grid gap-4">
      {photo && (
        <div className="relative mx-auto w-full max-w-md overflow-hidden rounded-control border border-line">
          <img src={photo} alt={t('scan.plate.photo')} className="block w-full" />
          {recognize.data?.region && <RegionBox region={recognize.data.region} />}
        </div>
      )}
      {recognize.isPending ? (
        <div role="status" className="grid gap-3">
          <p className="text-center text-fg-muted">{t('scan.plate.reading')}</p>
          <div className="skeleton mx-auto h-11 w-44" />
        </div>
      ) : recognize.error ? (
        <ErrorState error={recognize.error} />
      ) : recognize.data ? (
        <Result result={recognize.data} />
      ) : (
        <div className="grid justify-items-center gap-3 rounded-control bg-surface p-5 text-center text-sm text-fg-muted">
          <Illustration name="parking" />
          <p className="max-w-md">{t('scan.plate.hint')}</p>
        </div>
      )}

      <div className="grid gap-2 sm:grid-cols-2">
        {fileInput(camera, true)}
        {fileInput(gallery, false)}
        <button
          type="button"
          disabled={isBusy}
          onClick={() => open(camera.current)}
          className={PRIMARY_BUTTON}
        >
          <Icon name="camera" />
          {t(recognize.data ? 'scan.plate.again' : 'scan.plate.camera')}
        </button>
        <button
          type="button"
          disabled={isBusy}
          onClick={() => open(gallery.current)}
          className={SECONDARY_BUTTON}
        >
          <Icon name="upload" />
          {t('scan.plate.upload')}
        </button>
      </div>
      {recognize.data && (
        <button type="button" onClick={reset} className="justify-self-start text-sm underline">
          {t('scan.plate.clear')}
        </button>
      )}

      <div className="grid justify-items-center gap-1 border-t border-line pt-4 text-center">
        <SimulatedBadge />
        <button
          type="button"
          disabled={isBusy}
          onClick={() => void trySample()}
          className={SECONDARY_BUTTON}
        >
          {t('scan.plate.sample')}
        </button>
        <p className="text-xs text-fg-muted">{t('scan.plate.sampleHint')}</p>
      </div>
      <ReaderInfo status={status} />
    </div>
  );
}

function RegionBox({ region }: { region: NonNullable<PlateResult['region']> }) {
  return (
    <span
      aria-hidden="true"
      className="absolute rounded-sm border-2 border-accent"
      style={{
        left: `${region.x * 100}%`,
        top: `${region.y * 100}%`,
        width: `${region.width * 100}%`,
        height: `${region.height * 100}%`,
      }}
    />
  );
}

function Result({ result }: { result: PlateResult }) {
  const { t } = useTranslation();
  const area = (
    <p className="text-sm">
      {result.simulated && (
        <>
          <SimulatedBadge />{' '}
        </>
      )}
      <AiExplanation area="neural_networks" text={result.explanation} />
    </p>
  );
  return (
    <div role="status" className="grid gap-3">
      {result.plate && (
        <p className="flex flex-wrap items-center gap-3">
          <span className="rounded-chip border-2 border-fg bg-surface px-3 py-1 font-mono text-xl font-bold tracking-wider">
            {result.plate}
          </span>
          <span className="text-sm text-fg-muted">
            {t(`scan.plate.method.${result.method}`)} ·{' '}
            <CountUp text={percent(result.confidence)} />
          </span>
        </p>
      )}
      {area}
      {result.status === 'checked_in' && result.booking && (
        <div className="flex items-center gap-3 rounded-control bg-status-free/15 p-3 font-semibold">
          <SuccessCheck />
          <p>{t('scan.done', { spot: result.booking.spot_code })}</p>
        </div>
      )}
      {result.status === 'checked_in' && (
        <Link to="/bookings" className={PRIMARY_BUTTON}>
          {t('booking.showMine')}
        </Link>
      )}
      {result.status === 'check_in_failed' && result.error_key && (
        <p role="alert" className="text-sm font-semibold text-danger">
          {t(result.error_key, {
            ...result.error_params,
            defaultValue: t('errors.request_failed'),
          })}
        </p>
      )}
    </div>
  );
}

function ReaderInfo({ status }: { status: ReturnType<typeof useVisionStatus> }) {
  const { t } = useTranslation();
  if (status.isPending) return <LoadingState />;
  if (!status.data) return null;
  const { cnn, method } = status.data;
  return (
    <div className="grid gap-1 text-xs text-fg-muted">
      <p>{t(`scan.plate.reader.${method}`)}</p>
      {cnn && (
        <p>
          {t('scan.plate.cnnAccuracy', {
            chars: percent(cnn.test_char_accuracy),
            plates: percent(cnn.test_plate_accuracy),
            count: cnn.test_plates,
          })}
        </p>
      )}
    </div>
  );
}
