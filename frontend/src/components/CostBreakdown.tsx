import { useTranslation } from 'react-i18next';
import { formatMoney, isZero, type Cost } from '../api/payments';

/** The bands of a stay with their amounts, the fees, and the total. */
export function CostBreakdown({ cost }: { cost: Cost }) {
  const { t, i18n } = useTranslation();
  const money = (amount: string) => formatMoney(t, amount, i18n.language);
  const band = (name: string) => t(`tariffs.bands.${name}`, { defaultValue: name });
  const rows = [
    ...cost.lines.map((line) => ({
      label: line.overtime ? t('money.overtimeBand', { band: band(line.band) }) : band(line.band),
      amount: line.amount,
    })),
    { label: t('money.overtimeFee'), amount: cost.overtime_fee },
    { label: t('money.noShowFee'), amount: cost.no_show_fee },
  ].filter((row) => !isZero(row.amount));
  return (
    <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 text-sm tabular-nums">
      {rows.map((row, index) => (
        <div key={index} className="contents">
          <dt>{row.label}</dt>
          <dd className="text-right">{money(row.amount)}</dd>
        </div>
      ))}
      <dt className="border-t border-line pt-1.5 font-bold">{t('money.total')}</dt>
      <dd className="border-t border-line pt-1.5 text-right text-base font-bold">
        {money(cost.total)}
      </dd>
    </dl>
  );
}
