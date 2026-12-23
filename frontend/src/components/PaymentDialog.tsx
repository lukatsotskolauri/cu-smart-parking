import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { formatMoney, type Cost, type Money } from '../api/payments';
import { CostBreakdown } from './CostBreakdown';
import { ErrorState } from './States';
import { SuccessCheck } from './SuccessCheck';
import { SimulatedBadge } from './badges';
import { PRIMARY_BUTTON, SECONDARY_BUTTON } from './buttons';

/** How long the fake card check takes, so that the screen feels like a payment. */
const PROCESSING_MS = 1_200;
const FIELD =
  'h-11 w-full min-w-0 rounded-control border border-line bg-surface px-2.5 text-base tabular-nums md:text-sm';

interface Props {
  /** E.g. "Spot A-012". */
  title: string;
  cost: Cost;
  /** What is paid now; the total minus what was paid before. */
  amount: Money;
  /** Does the real work (booking or settling). The card data is never passed on. */
  onPay: () => Promise<unknown>;
  onClose: (paid: boolean) => void;
}

/**
 * A simulated payment screen. There is no card processing: the fields are not named, not
 * autofilled, not sent and not stored; "Pay" always succeeds after a short pause.
 */
export function PaymentDialog({ title, cost, amount, onPay, onClose }: Props) {
  const { t, i18n } = useTranslation();
  const dialog = useRef<HTMLDialogElement>(null);
  const [phase, setPhase] = useState<'form' | 'processing' | 'done'>('form');
  const [error, setError] = useState<unknown>(null);
  const money = formatMoney(t, amount, i18n.language);

  useEffect(() => {
    dialog.current?.showModal();
  }, []);

  const close = () => onClose(phase === 'done');
  const pay = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setPhase('processing');
    await new Promise((resolve) => setTimeout(resolve, PROCESSING_MS));
    try {
      await onPay();
      setPhase('done');
    } catch (failure) {
      setError(failure);
      setPhase('form');
    }
  };

  return (
    <dialog
      ref={dialog}
      aria-labelledby="payment-title"
      onCancel={(e) => {
        e.preventDefault();
        if (phase !== 'processing') close();
      }}
      className="m-auto w-[min(100%-1.5rem,28rem)] floating animate-enter p-0 text-fg backdrop:animate-fade backdrop:bg-backdrop"
    >
      <div data-simulated className="grid max-h-[90dvh] gap-4 overflow-y-auto p-4 sm:p-6">
        <header className="grid gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 id="payment-title" className="text-xl font-bold">
              {t('payment.title')}
            </h2>
            <SimulatedBadge />
          </div>
          <p className="text-sm text-fg-muted">{title}</p>
        </header>

        <CostBreakdown cost={cost} />

        {phase === 'done' ? (
          <div className="grid gap-3">
            <div className="grid justify-items-center gap-2 py-2">
              <SuccessCheck className="size-14" />
              <p role="status" className="text-section font-bold">
                {t('payment.done', { amount: money })}
              </p>
            </div>
            <button type="button" autoFocus onClick={close} className={PRIMARY_BUTTON}>
              {t('common.close')}
            </button>
          </div>
        ) : (
          <form onSubmit={(e) => void pay(e)} autoComplete="off" className="grid gap-3">
            <p className="rounded-control border border-dashed border-fg-muted p-3 text-sm">
              {t('payment.notice')}
            </p>
            <fieldset disabled={phase === 'processing'} className="grid grid-cols-2 gap-2 text-sm">
              <label className="col-span-2 grid gap-1">
                {t('payment.cardNumber')}
                <input
                  inputMode="numeric"
                  autoComplete="off"
                  placeholder="4242 4242 4242 4242"
                  maxLength={23}
                  className={FIELD}
                />
              </label>
              <label className="grid gap-1">
                {t('payment.expiry')}
                <input autoComplete="off" placeholder="12/30" maxLength={5} className={FIELD} />
              </label>
              <label className="grid gap-1">
                {t('payment.cvc')}
                <input
                  inputMode="numeric"
                  autoComplete="off"
                  placeholder="123"
                  maxLength={4}
                  className={FIELD}
                />
              </label>
            </fieldset>
            {error !== null && <ErrorState error={error} />}
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                disabled={phase === 'processing'}
                onClick={close}
                className={SECONDARY_BUTTON}
              >
                {t('payment.cancel')}
              </button>
              <button type="submit" disabled={phase === 'processing'} className={PRIMARY_BUTTON}>
                {phase === 'processing'
                  ? t('payment.processing')
                  : t('payment.pay', { amount: money })}
              </button>
            </div>
          </form>
        )}
      </div>
    </dialog>
  );
}
