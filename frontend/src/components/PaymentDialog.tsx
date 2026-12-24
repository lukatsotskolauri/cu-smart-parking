import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useVirtualClock } from '../api/health';
import { formatMoney, type Cost, type Money, type Payment } from '../api/payments';
import { EMPTY_CARD, FORMAT, invalidFields, type Card, type CardField } from '../lib/card';
import { CardPreview } from './CardPreview';
import { CostBreakdown } from './CostBreakdown';
import { Icon } from './Icon';
import { ErrorState } from './States';
import { SuccessCheck } from './SuccessCheck';
import { ICON_BUTTON, PRIMARY_BUTTON } from './buttons';

/** How long the fake card check takes, so that the screen feels like a payment. */
const PROCESSING_MS = 1_500;
const INPUT =
  'h-11 w-full min-w-0 rounded-control border border-line bg-surface px-3 text-base font-normal tabular-nums aria-invalid:border-danger';

interface Props {
  spotCode: string;
  /** The booked time, as text for the receipt. */
  period: string;
  cost: Cost;
  /** What is paid now; the total minus what was paid before. */
  amount: Money;
  /** Does the real work (booking or paying). The card is never passed on. */
  onPay: () => Promise<Payment | undefined>;
  /** What the payment was for, such as the check-in. The payment stays if this fails. */
  onPaid?: () => Promise<unknown>;
  /** Says that `onPaid` worked. */
  paidText?: string;
  onClose: (paid: boolean) => void;
}

/**
 * The checkout. No card is ever charged: what is typed stays in the state of this component, is
 * not sent, not stored and not offered to the browser's autofill, and is dropped once paid.
 */
export function PaymentDialog(props: Props) {
  const { spotCode, period, cost, amount, onPay, onPaid, paidText, onClose } = props;
  const { t, i18n } = useTranslation();
  const dialog = useRef<HTMLDialogElement>(null);
  const [phase, setPhase] = useState<'form' | 'processing' | 'done'>('form');
  const [error, setError] = useState<unknown>(null);
  const [payment, setPayment] = useState<Payment>();
  const [followUp, setFollowUp] = useState<'pending' | 'done' | { error: unknown } | null>(null);
  const isBusy = phase === 'processing' || followUp === 'pending';
  // The booking may change behind this screen once it is paid; the receipt must not.
  const [receipt] = useState({ spotCode, period, cost, amount });
  const money = formatMoney(t, receipt.amount, i18n.language);

  useEffect(() => {
    dialog.current?.showModal();
  }, []);

  const close = () => onClose(phase === 'done');
  const pay = async () => {
    setError(null);
    setPhase('processing');
    await new Promise((resolve) => setTimeout(resolve, PROCESSING_MS));
    try {
      setPayment(await onPay());
    } catch (failure) {
      setError(failure);
      setPhase('form');
      return;
    }
    setPhase('done');
    if (!onPaid) return;
    setFollowUp('pending');
    try {
      await onPaid();
      setFollowUp('done');
    } catch (failure) {
      setFollowUp({ error: failure });
    }
  };

  return (
    <dialog
      ref={dialog}
      aria-labelledby="payment-title"
      onCancel={(e) => {
        e.preventDefault();
        if (!isBusy) close();
      }}
      className="m-auto max-h-[calc(100dvh-1.5rem)] w-[min(100%-1.5rem,27rem)] floating animate-enter overflow-y-auto p-4 text-fg backdrop:animate-fade backdrop:bg-backdrop sm:p-6"
    >
      {phase === 'done' ? (
        <div className="grid gap-5">
          <div className="grid justify-items-center gap-2 pt-2 text-center">
            <SuccessCheck className="size-16" />
            <h2 id="payment-title" role="status" className="text-section font-bold">
              {t('payment.success')}
            </h2>
            {followUp === 'done' && <p className="text-sm font-semibold">{paidText}</p>}
          </div>
          {typeof followUp === 'object' && followUp && <ErrorState error={followUp.error} />}
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 rounded-control bg-surface p-4 text-sm [&>dd]:text-right [&>dd]:font-semibold [&>dt]:text-fg-muted">
            <dt>{t('list.spot')}</dt>
            <dd>{receipt.spotCode}</dd>
            <dt>{t('payment.time')}</dt>
            <dd>{receipt.period}</dd>
            <dt>{t('payment.amount')}</dt>
            <dd>{money}</dd>
            {payment && (
              <>
                <dt>{t('payment.id')}</dt>
                <dd>#{payment.id}</dd>
              </>
            )}
          </dl>
          <button
            type="button"
            autoFocus
            disabled={isBusy}
            onClick={close}
            className={PRIMARY_BUTTON}
          >
            {t('payment.finish')}
          </button>
        </div>
      ) : (
        <div className="grid gap-3 sm:gap-4">
          <header className="flex items-start justify-between gap-3">
            <div>
              <h2 id="payment-title" className="text-sm font-semibold text-fg-muted">
                {t('payment.title')} · {receipt.spotCode}
              </h2>
              <p className="text-3xl font-bold tracking-tight">{money}</p>
            </div>
            <button
              type="button"
              disabled={isBusy}
              onClick={close}
              aria-label={t('common.close')}
              className={`-mt-1.5 -mr-1.5 ${ICON_BUTTON}`}
            >
              <Icon name="close" />
            </button>
          </header>
          <CostBreakdown cost={receipt.cost} />
          <CardForm
            isBusy={isBusy}
            label={t('payment.pay', { amount: money })}
            error={error}
            onSubmit={() => void pay()}
          />
        </div>
      )}
    </dialog>
  );
}

interface FormProps {
  isBusy: boolean;
  label: string;
  error: unknown;
  /** Without the card: nobody else needs it. */
  onSubmit: () => void;
}

/** Holds the card only while it is on the screen. */
function CardForm({ isBusy, label, error, onSubmit }: FormProps) {
  const { t } = useTranslation();
  const { getNow } = useVirtualClock();
  const [card, setCard] = useState<Card>(EMPTY_CARD);
  const [checked, setChecked] = useState<CardField[]>([]);
  const [isBack, setBack] = useState(false);
  const form = useRef<HTMLFormElement>(null);
  const invalid = invalidFields(card, getNow());

  const submit = (e: FormEvent) => {
    e.preventDefault();
    setChecked(['number', 'name', 'expiry', 'cvc']);
    if (invalid.length === 0) onSubmit();
    else form.current?.querySelector<HTMLInputElement>(`#card-${invalid[0]}`)?.focus();
  };
  const field = (name: CardField, placeholder: string) => {
    const hasError = checked.includes(name) && invalid.includes(name);
    return (
      <div className="grid min-w-0 content-start gap-1 text-sm">
        <label htmlFor={`card-${name}`} className="font-semibold">
          {t(`payment.${name}`)}
        </label>
        <input
          id={`card-${name}`}
          value={card[name]}
          inputMode={name === 'name' ? 'text' : 'numeric'}
          autoComplete="off"
          placeholder={placeholder}
          aria-invalid={hasError}
          aria-describedby={hasError ? `card-${name}-error` : undefined}
          onFocus={() => setBack(name === 'cvc')}
          onBlur={() => card[name] && setChecked((all) => [...all, name])}
          onChange={(e) => setCard({ ...card, [name]: FORMAT[name](e.target.value) })}
          className={INPUT}
        />
        {hasError && (
          <p id={`card-${name}-error`} className="text-xs font-semibold text-danger">
            {t(`payment.invalid.${name}`)}
          </p>
        )}
      </div>
    );
  };

  return (
    <form
      ref={form}
      onSubmit={submit}
      noValidate
      autoComplete="off"
      className="grid gap-3 sm:gap-4"
    >
      <CardPreview card={card} isBack={isBack} />
      <fieldset disabled={isBusy} className="grid gap-3">
        {field('number', '0000 0000 0000 0000')}
        {field('name', t('payment.namePlaceholder'))}
        <div className="grid grid-cols-2 gap-3">
          {field('expiry', t('payment.expiryPlaceholder'))}
          {field('cvc', '000')}
        </div>
      </fieldset>
      {error !== null && <ErrorState error={error} />}
      <div className="grid gap-2">
        <button type="submit" disabled={isBusy} className={`${PRIMARY_BUTTON} min-h-12`}>
          {isBusy && (
            <span
              aria-hidden="true"
              className="size-4 animate-spin rounded-full border-2 border-current border-t-transparent"
            />
          )}
          {isBusy ? t('payment.processing') : label}
        </button>
        <p className="text-center text-xs text-fg-muted">{t('payment.demo')}</p>
      </div>
    </form>
  );
}
