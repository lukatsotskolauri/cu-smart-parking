import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  useAdminOperation,
  useAdminSpots,
  useChangeSpot,
  useDashboard,
  usePunctualityStats,
  type StatusCounts,
} from '../api/admin';
import { useBookingBusy } from '../api/bookings';
import { formatMoney } from '../api/payments';
import { zoneName } from '../api/parking';
import { ErrorState, LoadingState } from '../components/States';
import { OccupancyRing } from '../components/OccupancyRing';
import { SimulatedBadge } from '../components/badges';
import { SECONDARY_BUTTON } from '../components/buttons';
import { BookingTable } from './BookingTable';
import { Card, Stat } from './parts';

/** The lot right now, today's money and punctuality, VIP use, and the daily operations. */
export function Dashboard() {
  const { t, i18n } = useTranslation();
  const dashboard = useDashboard();
  const punctuality = usePunctualityStats();

  return (
    <div className="grid gap-4">
      {dashboard.error ? (
        <ErrorState error={dashboard.error} onRetry={() => void dashboard.refetch()} />
      ) : !dashboard.data ? (
        <LoadingState shape="cards" />
      ) : (
        <>
          <section className="grid gap-4 rounded-card bg-hero p-4 text-hero-fg sm:p-6">
            <h2 className="text-section font-bold">{t('admin.dashboard.lot')}</h2>
            <ul className="stagger grid gap-3 sm:grid-cols-3">
              {dashboard.data.lots.map((lot) => (
                <li key={lot.code}>
                  <LotHero counts={lot} />
                </li>
              ))}
            </ul>
            <details>
              <summary className="min-h-11 content-center text-sm font-semibold">
                {t('admin.dashboard.sections')}
              </summary>
              <ul className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {dashboard.data.zones.map((zone) => (
                  <li key={zone.code}>
                    <LotState counts={zone} />
                  </li>
                ))}
              </ul>
            </details>
          </section>

          <div className="grid gap-4 md:grid-cols-2">
            <Card title={t('admin.dashboard.revenue')} badge={<SimulatedBadge />}>
              <dl className="grid grid-cols-2 gap-2">
                <Stat
                  label={t('admin.dashboard.net')}
                  value={formatMoney(t, dashboard.data.revenue.net, i18n.language)}
                  big
                />
                <Stat
                  label={t('admin.dashboard.payments')}
                  value={String(dashboard.data.revenue.payments)}
                />
                <Stat
                  label={t('admin.dashboard.paid')}
                  value={formatMoney(t, dashboard.data.revenue.paid, i18n.language)}
                />
                <Stat
                  label={t('admin.dashboard.refunded')}
                  value={formatMoney(t, dashboard.data.revenue.refunded, i18n.language)}
                />
              </dl>
              {Object.keys(dashboard.data.revenue.by_type).length > 0 && (
                <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm text-fg-muted">
                  {Object.entries(dashboard.data.revenue.by_type).map(([type, amount]) => (
                    <li key={type}>
                      {t(`spot.types.${type}`)}: {formatMoney(t, amount, i18n.language)}
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            <Card title={t('admin.dashboard.vip')}>
              <dl className="grid grid-cols-2 gap-2">
                <Stat
                  label={t('admin.dashboard.vipInUse')}
                  value={t('admin.dashboard.ofSpots', {
                    used: dashboard.data.vip.in_use,
                    total: dashboard.data.vip.spots,
                  })}
                  big
                />
                <Stat
                  label={t('admin.dashboard.vipBookings')}
                  value={String(dashboard.data.vip.bookings_today)}
                />
                <Stat
                  label={t('admin.dashboard.vipMembers')}
                  value={String(dashboard.data.vip.by_members)}
                />
                <Stat
                  label={t('admin.dashboard.vipPrepaid')}
                  value={String(dashboard.data.vip.prepaid)}
                />
              </dl>
              <p className="mt-2 text-sm text-fg-muted">
                {t('admin.dashboard.vipRevenue', {
                  amount: formatMoney(t, dashboard.data.vip.revenue_today, i18n.language),
                })}
              </p>
            </Card>
          </div>
        </>
      )}

      <Card title={t('admin.dashboard.punctuality')}>
        {punctuality.error ? (
          <ErrorState error={punctuality.error} onRetry={() => void punctuality.refetch()} />
        ) : !punctuality.data ? (
          <LoadingState />
        ) : (
          <>
            <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              <Stat
                label={t('admin.dashboard.onTime')}
                value={
                  punctuality.data.on_time_percent === null
                    ? t('common.none')
                    : t('common.percent', { value: Math.round(punctuality.data.on_time_percent) })
                }
                big
              />
              <Stat
                label={t('admin.dashboard.arrivals')}
                value={String(punctuality.data.arrivals)}
              />
              <Stat label={t('admin.dashboard.early')} value={String(punctuality.data.early)} />
              <Stat
                label={t('admin.dashboard.late')}
                value={
                  punctuality.data.average_lateness_minutes === null
                    ? String(punctuality.data.late_arrivals)
                    : t('admin.dashboard.lateBy', {
                        count: punctuality.data.late_arrivals,
                        minutes: Math.round(punctuality.data.average_lateness_minutes),
                      })
                }
              />
              <Stat
                label={t('admin.dashboard.noShows')}
                value={String(punctuality.data.no_shows)}
              />
              <Stat
                label={t('admin.dashboard.overstayed')}
                value={t('admin.dashboard.ofDepartures', {
                  count: punctuality.data.overstayed,
                  total: punctuality.data.departures,
                })}
              />
            </dl>
            <p className="mt-2 text-xs text-fg-muted">
              {t('admin.dashboard.tolerance', { minutes: punctuality.data.tolerance_minutes })}
            </p>
          </>
        )}
      </Card>

      <Card title={t('admin.dashboard.operations')}>
        <Operations />
      </Card>
    </div>
  );
}

/** A lot in the header: a ring with its load, and the counts as text. */
function LotHero({ counts }: { counts: StatusCounts }) {
  const { t, i18n } = useTranslation();
  const load = counts.total ? Math.round(((counts.total - counts.free) / counts.total) * 100) : 0;
  return (
    <div className="flex h-full items-center gap-3 rounded-control bg-hero-fg/10 p-3">
      <OccupancyRing load={load} text={t('common.percent', { value: load })} />
      <div className="min-w-0 text-sm">
        <p className="font-bold break-words">{zoneName(counts, i18n.language)}</p>
        <p>{t('admin.dashboard.free', { count: counts.free })}</p>
        <p>
          {t('admin.dashboard.booked', { count: counts.booked })} ·{' '}
          {t('admin.dashboard.occupied', { count: counts.occupied })}
        </p>
        {counts.closed > 0 && <p>{t('admin.dashboard.closed', { count: counts.closed })}</p>}
      </div>
    </div>
  );
}

function LotState({ counts }: { counts: StatusCounts }) {
  const { t, i18n } = useTranslation();
  const width = (n: number) => `${counts.total ? (n / counts.total) * 100 : 0}%`;
  return (
    <div className="grid gap-1.5 rounded-control bg-surface-raised p-3 text-fg">
      <p className="flex justify-between gap-2 font-semibold">
        <span className="min-w-0 break-words">{zoneName(counts, i18n.language)}</span>
        <span className="shrink-0 text-fg-muted">{counts.code}</span>
      </p>
      <span className="flex h-3 overflow-hidden rounded-full bg-status-free" aria-hidden="true">
        <span className="h-full bg-status-occupied" style={{ width: width(counts.occupied) }} />
        <span className="h-full bg-status-booked" style={{ width: width(counts.booked) }} />
      </span>
      <p className="flex flex-wrap gap-x-3 text-sm">
        <span>{t('admin.dashboard.free', { count: counts.free })}</span>
        <span>{t('admin.dashboard.booked', { count: counts.booked })}</span>
        <span>{t('admin.dashboard.occupied', { count: counts.occupied })}</span>
        {counts.closed > 0 && (
          <span className="text-fg-muted">
            {t('admin.dashboard.closed', { count: counts.closed })}
          </span>
        )}
      </p>
    </div>
  );
}

function Operations() {
  const { t } = useTranslation();
  const operation = useAdminOperation();
  const isBusy = useBookingBusy();
  const spots = useAdminSpots();
  const changeSpot = useChangeSpot();
  const [spotId, setSpotId] = useState<number | ''>('');
  const active = spots.data?.flatMap((z) => z.spots.filter((s) => s.is_active)) ?? [];

  return (
    <div className="grid gap-4">
      <BookingTable
        onOperation={(id, op) => operation.mutate({ id, operation: op })}
        isBusy={isBusy}
        error={operation.error}
      />
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (spotId !== '') changeSpot.mutate({ id: spotId, is_active: false });
          setSpotId('');
        }}
      >
        <label className="grid flex-1 gap-1 text-sm font-semibold sm:flex-none">
          {t('admin.dashboard.closeSpot')}
          <select
            value={spotId}
            onChange={(e) => setSpotId(e.target.value ? Number(e.target.value) : '')}
            className="min-h-11 rounded-control border border-line bg-surface px-2 font-normal sm:w-56"
          >
            <option value="">{t('admin.dashboard.chooseSpot')}</option>
            {active.map((s) => (
              <option key={s.id} value={s.id}>
                {s.code}
              </option>
            ))}
          </select>
        </label>
        <button
          type="submit"
          disabled={spotId === '' || changeSpot.isPending}
          className={SECONDARY_BUTTON}
        >
          {t('admin.spots.close')}
        </button>
      </form>
      {changeSpot.error && <ErrorState error={changeSpot.error} />}
    </div>
  );
}
