import { useQueryClient, type Mutation } from '@tanstack/react-query';
import type { TFunction } from 'i18next';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { MUTATION_KEY } from '../api/bookings';
import { errorText } from '../api/client';
import { formatMoney } from '../api/payments';
import { Icon } from './Icon';
import { SuccessCheck } from './SuccessCheck';
import { SimulatedBadge } from './badges';

const VISIBLE_MS = 4_500;
const MAX_TOASTS = 3;

interface Toast {
  id: number;
  kind: 'success' | 'error';
  text: string;
  /** Payments are never real. */
  simulated?: boolean;
}

/** What the answers to changes of bookings have in common. */
interface Answer {
  spot_code?: string;
  payments?: { amount: string; status: string }[];
  /** A read plate carries the booking it checked in. */
  status?: string;
  booking?: { spot_code: string } | null;
}

/** The message for a change that worked, or null if the screen itself says enough. */
function success(
  t: TFunction,
  language: string,
  { state: { variables, data } }: Mutation<unknown, unknown, unknown, unknown>,
): Omit<Toast, 'id'> | null {
  const answer = (data ?? {}) as Answer;
  const spot = answer.spot_code ?? answer.booking?.spot_code;
  const message = (key: string): Omit<Toast, 'id'> => ({
    kind: 'success',
    text: t(`toast.${key}`, { spot }),
  });

  if (typeof variables === 'number') {
    const amount = answer.payments?.at(-1)?.amount;
    return {
      ...message('paid'),
      text: amount
        ? t('payment.done', { amount: formatMoney(t, amount, language) })
        : t('toast.paid'),
      simulated: true,
    };
  }
  if (variables instanceof Blob) {
    return answer.status === 'checked_in' && spot ? message('checkedIn') : null;
  }
  const { path, method, operation } = (variables ?? {}) as {
    path?: string;
    method?: string;
    operation?: string;
  };
  const action = operation ?? (method === 'DELETE' ? 'cancel' : path?.split('/').at(-1));
  switch (action) {
    case 'bookings':
      return message('booked');
    case 'check-in':
      return message('checkedIn');
    case 'check-out':
      return message('checkedOut');
    case 'extend':
      return message('extended');
    case 'leaving-soon':
      return message('leavingSoon');
    case 'cancel':
      return message('cancelled');
    default:
      return null;
  }
}

/**
 * Short messages about bookings and payments: below the top bar, on phones above the navigation.
 * It only listens to the changes that the screens send.
 */
export function Toaster() {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const [toasts, setToasts] = useState<Toast[]>([]);
  const remove = (id: number) => setToasts((all) => all.filter((toast) => toast.id !== id));

  useEffect(() => {
    let lastId = 0;
    return queryClient.getMutationCache().subscribe((event) => {
      if (event.type !== 'updated' || event.mutation.options.mutationKey !== MUTATION_KEY) return;
      const toast =
        event.action.type === 'success'
          ? success(t, i18n.language, event.mutation)
          : event.action.type === 'error'
            ? ({ kind: 'error', text: errorText(t, event.action.error) } as const)
            : null;
      if (toast) setToasts((all) => [...all, { ...toast, id: ++lastId }].slice(-MAX_TOASTS));
    });
  }, [queryClient, t, i18n]);

  return (
    <div
      role="status"
      aria-label={t('toast.label')}
      // Above the navigation, or above the sheet while one is open.
      className="pointer-events-none fixed inset-x-3 bottom-[calc(4.25rem+env(safe-area-inset-bottom))] z-50 max-md:in-[body:has([data-handle])]:bottom-[calc(60dvh+0.5rem)] grid gap-2 md:top-17 md:right-4 md:bottom-auto md:left-auto md:w-88"
    >
      {toasts.map((toast) => (
        <ToastCard key={toast.id} toast={toast} onDone={() => remove(toast.id)} />
      ))}
    </div>
  );
}

function ToastCard({ toast, onDone }: { toast: Toast; onDone: () => void }) {
  const { t } = useTranslation();

  // A toast behind the payment screen waits until that is closed.
  useEffect(() => {
    let left = VISIBLE_MS;
    const timer = setInterval(() => {
      if (!document.querySelector('dialog[open]')) left -= 250;
      if (left <= 0) onDone();
    }, 250);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- one timer per toast
  }, []);

  return (
    <div className="floating pointer-events-auto flex animate-toast items-center [--toast-y:2rem] md:[--toast-x:3rem] md:[--toast-y:0] gap-3 p-2 pl-3">
      {toast.kind === 'success' ? (
        <SuccessCheck className="size-7" />
      ) : (
        <Icon name="error" className="size-6 text-danger" />
      )}
      <p className="min-w-0 flex-1 text-sm font-semibold break-words">
        {toast.text} {toast.simulated && <SimulatedBadge />}
      </p>
      <button
        type="button"
        onClick={onDone}
        aria-label={t('common.close')}
        className="flex size-11 shrink-0 items-center justify-center rounded-control text-fg-muted hover:text-fg"
      >
        <Icon name="close" className="size-4" />
      </button>
    </div>
  );
}
