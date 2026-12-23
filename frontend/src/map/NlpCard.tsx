import type { UseMutationResult } from '@tanstack/react-query';
import type { TFunction } from 'i18next';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { bookingCalls, useBookingAction, useBookingBusy, type Booking } from '../api/bookings';
import type { ParsedBooking } from '../api/nlp';
import { formatMoney } from '../api/payments';
import { Icon } from '../components/Icon';
import { ErrorState, LoadingState } from '../components/States';
import { AiExplanation } from '../components/badges';
import { PRIMARY_BUTTON, SECONDARY_BUTTON } from '../components/buttons';
import { formatDay } from '../lib/time';
import { useSessionStore } from '../stores/session';
import type { BookingDraft } from './BookingForm';

const INPUT =
  'h-11 w-full min-w-0 rounded-lg border border-line bg-surface px-3 text-base md:text-sm';

/** "Type your request…": one line, sent with Enter. */
export function NlpInput({ onAsk, isBusy }: { onAsk: (text: string) => void; isBusy: boolean }) {
  const { t } = useTranslation();
  const [text, setText] = useState('');
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (text.trim()) onAsk(text.trim());
  };
  return (
    <form onSubmit={submit} className="flex gap-2" role="search" aria-label={t('nlp.title')}>
      <label className="relative min-w-0 flex-1">
        <span className="sr-only">{t('nlp.title')}</span>
        <Icon
          name="chat"
          className="pointer-events-none absolute top-1/2 left-2.5 size-5 -translate-y-1/2 text-fg-muted"
        />
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          maxLength={300}
          enterKeyHint="send"
          placeholder={t('nlp.placeholder')}
          className={`${INPUT} pl-9`}
        />
      </label>
      <button
        type="submit"
        disabled={isBusy || !text.trim()}
        aria-label={t('nlp.send')}
        className={`${PRIMARY_BUTTON} w-11 shrink-0 px-0`}
      >
        <Icon name="send" />
      </button>
    </form>
  );
}

function formatMinutes(t: TFunction, minutes: number): string {
  const [hours, rest] = [Math.floor(minutes / 60), minutes % 60];
  const parts = [];
  if (hours) parts.push(t('nlp.hours', { count: hours }));
  if (rest) parts.push(t('nlp.minutes', { count: rest }));
  return parts.join(' ');
}

interface Props {
  parse: UseMutationResult<ParsedBooking, Error, string>;
  onAsk: (text: string) => void;
  /** Open the spot with the form filled in: to change something, or to pay in advance. */
  onOpen: (spotId: number, draft: BookingDraft) => void;
  onBooked: (booking: Booking) => void;
  onClose: () => void;
}

/** What the typed request was understood as, to confirm before booking. */
export function NlpCard({ parse, onAsk, onOpen, onBooked, onClose }: Props) {
  const { t, i18n } = useTranslation();
  const booking = useBookingAction();
  const isBusy = useBookingBusy();
  const isLoggedIn = useSessionStore((s) => s.user !== null);
  const [answer, setAnswer] = useState('');
  const { data, error, isPending } = parse;

  const content = () => {
    if (isPending) return <LoadingState />;
    if (error) return <ErrorState error={error} />;
    if (!data) return null;
    const { fields, suggestion } = data;
    const none = t('nlp.none');
    const rows: [string, string][] = [
      [
        'nlp.fields.date',
        fields.date ? formatDay(t, new Date(`${fields.date}T12:00:00+04:00`)) : none,
      ],
      [
        'nlp.fields.time',
        data.intent === 'price' && !fields.start_time ? t('nlp.now') : (fields.start_time ?? none),
      ],
      [
        'nlp.fields.duration',
        fields.duration_minutes ? formatMinutes(t, fields.duration_minutes) : none,
      ],
      [
        'nlp.fields.zone',
        data.unknown_zone
          ? t('nlp.unknownZone', { zone: data.unknown_zone })
          : (fields.zone_preference ?? (fields.lot ? t(`nlp.lots.${fields.lot}`) : t('nlp.any'))),
      ],
      [
        'nlp.fields.spotType',
        fields.spot_type ? t(`spot.types.${fields.spot_type}`) : t('nlp.any'),
      ],
    ];
    const missing = data.missing[0];
    const draft: BookingDraft | null =
      data.start && fields.duration_minutes
        ? { start: new Date(data.start), hours: fields.duration_minutes / 60 }
        : null;
    const ask = (e: FormEvent) => {
      e.preventDefault();
      if (!answer.trim()) return;
      onAsk(`${data.text} ${answer.trim()}`);
      setAnswer('');
    };

    return (
      <>
        <p className="rounded-lg bg-surface px-3 py-2 text-sm italic">“{data.text}”</p>
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
          {rows.map(([label, value]) => (
            <div key={label} className="contents">
              <dt className="text-fg-muted">{t(label)}</dt>
              <dd className="font-semibold">{value}</dd>
            </div>
          ))}
          <dt className="text-fg-muted">{t('nlp.confidence')}</dt>
          <dd className="font-semibold tabular-nums">{Math.round(data.confidence * 100)}%</dd>
        </dl>
        <p role="status" className="text-sm">
          <AiExplanation area="nlp" text={data.explanation} />
        </p>
        {missing ? (
          <form onSubmit={ask} className="grid gap-2">
            <label className="grid gap-1 text-sm font-semibold">
              {t(`nlp.ask.${missing}`)}
              <input
                value={answer}
                onChange={(e) => setAnswer(e.target.value)}
                maxLength={100}
                placeholder={t(`nlp.example.${missing}`)}
                className={INPUT}
              />
            </label>
            <button type="submit" disabled={!answer.trim()} className={PRIMARY_BUTTON}>
              {t('nlp.answer')}
            </button>
          </form>
        ) : (
          <>
            {data.price && (
              <p className="flex items-baseline justify-between gap-3 border-t border-line pt-3">
                <span className="text-sm text-fg-muted">{t('nlp.price')}</span>
                <span className="text-xl font-bold tabular-nums">
                  {formatMoney(t, data.price, i18n.language)}
                </span>
              </p>
            )}
            {data.problem && (
              <p role="alert" className="text-sm font-semibold text-danger">
                {t(data.problem, {
                  ...data.problem_params,
                  defaultValue: t('errors.request_failed'),
                })}
              </p>
            )}
            {booking.error && <ErrorState error={booking.error} />}
            {suggestion && draft && data.intent === 'book' && (
              <div className="grid gap-2">
                {!isLoggedIn ? (
                  <p className="text-sm text-fg-muted">{t('spot.loginToBook')}</p>
                ) : suggestion.prepay ? (
                  <button
                    type="button"
                    onClick={() => onOpen(suggestion.spot_id, draft)}
                    className={PRIMARY_BUTTON}
                  >
                    {t('nlp.prepay', { spot: suggestion.spot_code })}
                  </button>
                ) : (
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={() =>
                      data.start &&
                      data.end &&
                      booking.mutate(
                        bookingCalls.create({
                          spot_id: suggestion.spot_id,
                          start: data.start,
                          end: data.end,
                        }),
                        { onSuccess: onBooked },
                      )
                    }
                    className={PRIMARY_BUTTON}
                  >
                    {t('nlp.book', { spot: suggestion.spot_code })}
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => onOpen(suggestion.spot_id, draft)}
                  className={SECONDARY_BUTTON}
                >
                  {t('nlp.change')}
                </button>
              </div>
            )}
          </>
        )}
      </>
    );
  };

  return (
    <aside
      aria-labelledby="nlp-title"
      className="grid max-h-3/5 shrink-0 content-start gap-3 overflow-y-auto border-t border-line bg-surface-raised p-4 md:max-h-full md:w-80 md:border-t-0 md:border-l"
    >
      <div className="flex items-center justify-between gap-3">
        <h2 id="nlp-title" className="text-lg font-bold">
          {t('nlp.understood')}
        </h2>
        <button
          type="button"
          onClick={onClose}
          aria-label={t('common.close')}
          className="-m-1 flex size-11 items-center justify-center rounded-lg hover:bg-surface"
        >
          <Icon name="close" />
        </button>
      </div>
      {content()}
    </aside>
  );
}
