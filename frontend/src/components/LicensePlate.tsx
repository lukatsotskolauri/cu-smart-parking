import { useTranslation } from 'react-i18next';

/** A Georgian number plate, drawn; the same by day and by night, like a real one. */
export function LicensePlate({ number, className = '' }: { number: string; className?: string }) {
  const { t } = useTranslation();
  return (
    <svg
      viewBox="0 0 520 112"
      role="img"
      aria-label={`${t('profile.plate')}: ${number}`}
      className={`font-plate font-bold ${className}`}
    >
      <rect width={520} height={112} rx={14} className="fill-plate-line" />
      <rect x={5} y={5} width={510} height={102} rx={10} className="fill-plate" />
      <path d="M15 5h41v102H15A10 10 0 0 1 5 97V15A10 10 0 0 1 15 5Z" className="fill-plate-band" />
      <text x={30.5} y={94} fontSize={28} textAnchor="middle" className="fill-plate">
        GE
      </text>
      <text
        x={286}
        y={86}
        fontSize={86}
        textAnchor="middle"
        // The same width in every font of the stack.
        textLength={Math.min(420, number.length * 44)}
        lengthAdjust="spacingAndGlyphs"
        className="fill-plate-line"
      >
        {number}
      </text>
    </svg>
  );
}
