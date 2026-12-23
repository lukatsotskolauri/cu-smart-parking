import { useTranslation } from 'react-i18next';

/** A chance in percent as a small ring that fills up; `label` says it in words. */
export function ConfidenceRing({ percent, label }: { percent: number; label: string }) {
  const { t } = useTranslation();
  return (
    <span
      role="img"
      aria-label={label}
      title={label}
      className="relative grid size-13 shrink-0 place-items-center"
    >
      <svg viewBox="0 0 40 40" aria-hidden="true" className="absolute inset-0 -rotate-90">
        <circle cx={20} cy={20} r={17} fill="none" strokeWidth={4} className="stroke-line" />
        <circle
          cx={20}
          cy={20}
          r={17}
          fill="none"
          strokeWidth={4}
          strokeLinecap="round"
          pathLength={100}
          strokeDasharray={`${percent} 100`}
          className="animate-ring stroke-accent transition-[stroke-dasharray] duration-500"
        />
      </svg>
      <span aria-hidden="true" className="text-xs font-bold">
        {t('common.percent', { value: percent })}
      </span>
    </span>
  );
}
