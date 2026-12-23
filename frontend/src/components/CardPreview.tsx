import { useTranslation } from 'react-i18next';
import type { Card } from '../lib/card';

const SIDE =
  'absolute inset-0 rounded-card bg-hero text-hero-fg shadow-float backface-hidden select-none';

/** A card of no bank that shows what is typed, and its back while the CVC is entered. */
export function CardPreview({ card, isBack }: { card: Card; isBack: boolean }) {
  const { t } = useTranslation();
  const number = card.number.replace(/\s/g, '').padEnd(16, '•');
  return (
    <div aria-hidden="true" className="mx-auto w-full max-w-60 perspective-distant sm:max-w-76">
      <div
        className={`relative aspect-[1.6] transition-transform duration-500 ease-soft transform-3d ${
          isBack ? 'rotate-y-180' : ''
        }`}
      >
        <div className={`${SIDE} flex flex-col justify-between p-4 sm:p-5`}>
          <svg viewBox="0 0 40 30" className="h-7 w-fit fill-hero-line stroke-hero-fg/60">
            <rect x={1} y={1} width={38} height={28} rx={5} />
            <path d="M1 11h12v8H1M39 11H27v8h12M13 1v28M27 1v28" fill="none" />
          </svg>
          <p className="flex justify-between text-lg font-semibold sm:text-xl">
            {number.match(/.{4}/g)!.map((group, index) => (
              <span key={index}>{group}</span>
            ))}
          </p>
          <div className="flex items-end justify-between gap-4 text-sm">
            <span className="min-w-0 truncate font-semibold uppercase">
              {card.name || t('payment.namePlaceholder')}
            </span>
            <span className="shrink-0 font-semibold">{card.expiry || '••/••'}</span>
          </div>
        </div>
        <div className={`${SIDE} rotate-y-180 pt-5`}>
          <div className="h-9 bg-map-shadow" />
          <div className="mx-4 mt-4 flex h-8 items-center justify-end rounded-chip bg-hero-fg/85 px-3 font-semibold text-brand-900 italic">
            {card.cvc.padEnd(3, '•')}
          </div>
          <p className="mx-5 mt-1 text-right text-xs">{t('payment.cvc')}</p>
        </div>
      </div>
    </div>
  );
}
