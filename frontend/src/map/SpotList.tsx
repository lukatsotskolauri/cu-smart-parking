import { useMemo, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { useVirtualClock } from '../api/health';
import { zoneLoad, zoneName, type Spot, type SpotType, type Zone } from '../api/parking';
import { formatMoney, useHourPrices } from '../api/payments';
import { useSpotChances } from '../api/predict';
import { Countdown } from '../components/Countdown';
import { Icon } from '../components/Icon';
import { OccupancyRing } from '../components/OccupancyRing';
import { EmptyState, LoadingState } from '../components/States';
import { StatusChip } from '../components/StatusChip';
import { AreaBadge } from '../components/badges';
import { PRIMARY_BUTTON, SECONDARY_BUTTON } from '../components/buttons';
import { formatTime, nextQuarter } from '../lib/time';
import { useMediaQuery } from '../lib/useMediaQuery';
import { TypeGlyph } from './glyphs';
import type { MapLot } from './geometry';
import { SORTS, NO_FILTERS, arrange, type Filters, type LotGroup, type Sort } from './arrange';
import { STATUSES, STATUS_STYLE } from './status';

const TYPES: SpotType[] = ['regular', 'vip', 'disabled', 'staff', 'ev'];

/** A driver looks for a spot now, so the list starts with those. */
const START: Filters = { ...NO_FILTERS, statuses: ['free', 'leaving_soon'] };

const isOpenNow = (spot: Spot) => spot.status === 'free' || spot.status === 'leaving_soon';

interface Props {
  lots: MapLot[];
  selectedId: number | null;
  onSelect: (spot: Spot) => void;
  /** Something covers the right side from tablets on. */
  hasPanel: boolean;
}

/** The map as text: the spots by lot and section, to search, filter and sort. */
export function SpotList({ lots, selectedId, onSelect, hasPanel }: Props) {
  const { t, i18n } = useTranslation();
  const [filters, setFilters] = useState(START);
  const [sort, setSort] = useState<Sort>('nearest');
  const [closed, setClosed] = useState<number[]>([]);
  // The table needs its width: next to an open panel only large screens have it.
  const isTable = useMediaQuery(hasPanel ? '(min-width: 1360px)' : '(min-width: 1024px)');

  const { now } = useVirtualClock();
  const moment = now && nextQuarter(now);
  const at = moment?.toISOString();
  const time = moment ? formatTime(moment) : '';

  const spots = useMemo(() => lots.flatMap((l) => l.zones.flatMap((z) => z.spots)), [lots]);
  const prices = useHourPrices(spots, at);
  const { chances, isPending } = useSpotChances(spots.filter(isOpenNow), at);
  const groups = arrange(lots, filters, sort, {
    price: (s) => prices.get(s.type),
    chance: (s) => chances.get(s.id),
  });
  const count = groups.reduce(
    (n, group) => n + group.sections.reduce((m, section) => m + section.spots.length, 0),
    0,
  );

  const cells = (spot: Spot): SpotCells => {
    const price = prices.get(spot.type);
    const percent = chances.get(spot.id);
    return {
      availability: spot.leaving_at ? (
        <span className="font-semibold">
          <Countdown until={spot.leaving_at} />
        </span>
      ) : !isOpenNow(spot) ? (
        <span className="text-fg-muted">{t('common.none')}</span>
      ) : percent === undefined ? (
        isPending ? (
          <span className="skeleton block h-4 w-24" />
        ) : (
          <span className="text-fg-muted">{t('common.none')}</span>
        )
      ) : percent === 0 ? (
        <span className="text-fg-muted">{t('list.notForYou')}</span>
      ) : (
        <Chance percent={percent} label={t('list.chanceValue', { percent, time })} />
      ),
      price: price ? (
        t('list.perHour', { amount: formatMoney(t, price, i18n.language) })
      ) : (
        <span className="skeleton inline-block h-4 w-14" />
      ),
      walk: t('list.meters', { value: Math.round(spot.walk_m) }),
      book: (
        <button
          type="button"
          aria-label={t('list.book', { spot: spot.code })}
          aria-pressed={spot.id === selectedId}
          onClick={() => onSelect(spot)}
          className={`${isOpenNow(spot) ? PRIMARY_BUTTON : SECONDARY_BUTTON} text-sm`}
        >
          {t('list.action')}
        </button>
      ),
    };
  };

  return (
    <section
      aria-label={t('list.label')}
      className={`transition-[padding] duration-200 ${hasPanel ? 'md:pr-90' : ''}`}
    >
      <Toolbar lots={lots} filters={filters} onFilters={setFilters} sort={sort} onSort={setSort} />
      <div className="mx-auto grid max-w-6xl gap-4 p-3 pb-10 sm:p-4 sm:pb-10">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-sm text-fg-muted">
          <p role="status" className="font-semibold text-fg">
            {t('list.shown', { count })}
          </p>
          <p>
            <AreaBadge area="uncertainty" /> {t('list.chance', { time })}
          </p>
        </div>
        {count === 0 ? (
          <EmptyState art="parking" text={t('list.empty')}>
            <button type="button" onClick={() => setFilters(NO_FILTERS)} className={PRIMARY_BUTTON}>
              {t('list.clear')}
            </button>
          </EmptyState>
        ) : sort === 'likely' && isPending ? (
          // The order is known only when every chance is.
          <LoadingState shape="list" />
        ) : (
          groups.map((group) => {
            const { id } = group.mapLot.lot;
            return (
              <Lot
                key={id}
                group={group}
                isOpen={!closed.includes(id)}
                onToggle={() =>
                  setClosed(closed.includes(id) ? closed.filter((c) => c !== id) : [...closed, id])
                }
              >
                {isTable ? (
                  <SpotTable group={group} cells={cells} selectedId={selectedId} time={time} />
                ) : (
                  <SpotCards
                    group={group}
                    cells={cells}
                    selectedId={selectedId}
                    isWide={!hasPanel}
                  />
                )}
              </Lot>
            );
          })
        )}
      </div>
    </section>
  );
}

interface SpotCells {
  availability: ReactNode;
  price: ReactNode;
  walk: ReactNode;
  book: ReactNode;
}

const toggled = <T,>(all: T[], value: T) =>
  all.includes(value) ? all.filter((v) => v !== value) : [...all, value];

function Toolbar({
  lots,
  filters,
  onFilters,
  sort,
  onSort,
}: {
  lots: MapLot[];
  filters: Filters;
  onFilters: (filters: Filters) => void;
  sort: Sort;
  onSort: (sort: Sort) => void;
}) {
  const { t, i18n } = useTranslation();
  const isFiltered =
    filters.search !== '' ||
    filters.statuses.length + filters.types.length + filters.lots.length > 0;
  return (
    <div className="sticky top-0 z-10 border-b border-line bg-glass">
      <div className="mx-auto grid max-w-6xl gap-2 p-3 sm:px-4">
        <div className="flex gap-2">
          <label className="relative min-w-0 flex-1">
            <span className="sr-only">{t('list.search')}</span>
            <Icon
              name="search"
              className="pointer-events-none absolute top-3 left-3 size-5 text-fg-muted"
            />
            <input
              type="search"
              value={filters.search}
              maxLength={20}
              placeholder={t('list.placeholder')}
              onChange={(e) => onFilters({ ...filters, search: e.target.value })}
              className="h-11 w-full rounded-control border border-line bg-surface pr-2 pl-10 text-base sm:text-sm"
            />
          </label>
          <label className="flex min-w-0 shrink items-center gap-2 text-sm">
            <span className="whitespace-nowrap text-fg-muted max-lg:sr-only">{t('list.sort')}</span>
            <select
              value={sort}
              onChange={(e) => onSort(e.target.value as Sort)}
              className="h-11 w-full min-w-0 rounded-control border border-line bg-surface px-2 text-sm font-semibold max-sm:max-w-42"
            >
              {SORTS.map((key) => (
                <option key={key} value={key}>
                  {t(`list.${key}`)}
                </option>
              ))}
            </select>
          </label>
        </div>
        {/* One line that scrolls sideways on phones and tablets. */}
        <div
          role="group"
          aria-label={t('list.filters')}
          className="-mx-3 flex items-center gap-1.5 overflow-x-auto px-3 [scrollbar-width:none] sm:-mx-4 sm:px-4 lg:flex-wrap"
        >
          <Group label={t('spot.status')}>
            {STATUSES.map((status) => (
              <Chip
                key={status}
                isOn={filters.statuses.includes(status)}
                onClick={() =>
                  onFilters({ ...filters, statuses: toggled(filters.statuses, status) })
                }
              >
                <span
                  aria-hidden="true"
                  className={`size-2.5 rounded-full ${STATUS_STYLE[status].dot}`}
                />
                {t(`status.${status}`)}
              </Chip>
            ))}
          </Group>
          <Group label={t('spot.type')}>
            {TYPES.map((type) => (
              <Chip
                key={type}
                isOn={filters.types.includes(type)}
                onClick={() => onFilters({ ...filters, types: toggled(filters.types, type) })}
              >
                <TypeIcon type={type} className="size-4" />
                {t(`spot.types.${type}`)}
              </Chip>
            ))}
          </Group>
          <Group label={t('spot.lot')}>
            {lots.map(({ lot }) => (
              <Chip
                key={lot.code}
                isOn={filters.lots.includes(lot.code)}
                onClick={() => onFilters({ ...filters, lots: toggled(filters.lots, lot.code) })}
              >
                {zoneName(lot, i18n.language)}
              </Chip>
            ))}
          </Group>
          {isFiltered && (
            <Chip onClick={() => onFilters(NO_FILTERS)}>
              <Icon name="close" className="size-4" />
              {t('list.clear')}
            </Chip>
          )}
        </div>
      </div>
    </div>
  );
}

const Group = ({ label, children }: { label: string; children: ReactNode }) => (
  <div
    role="group"
    aria-label={label}
    className="flex gap-1.5 not-last:border-r not-last:border-line not-last:pr-1.5 lg:not-last:border-none lg:not-last:pr-0"
  >
    {children}
  </div>
);

/** `isOn` undefined: a plain button instead of a filter. */
const Chip = ({
  isOn,
  onClick,
  children,
}: {
  isOn?: boolean;
  onClick: () => void;
  children: ReactNode;
}) => (
  <button
    type="button"
    aria-pressed={isOn}
    onClick={onClick}
    className="flex h-10 shrink-0 items-center gap-1.5 rounded-full border border-line bg-surface-raised px-3 text-sm font-semibold whitespace-nowrap hover:border-accent aria-pressed:border-accent aria-pressed:bg-accent-soft aria-pressed:text-accent-soft-fg"
  >
    {children}
  </button>
);

function TypeIcon({ type, className }: { type: SpotType; className: string }) {
  if (type === 'regular') return <Icon name="car" className={className} />;
  return (
    <span className={type === 'vip' ? 'text-vip' : ''}>
      <TypeGlyph type={type} size="1.15em" />
    </span>
  );
}

function Lot({
  group: { mapLot },
  isOpen,
  onToggle,
  children,
}: {
  group: LotGroup;
  isOpen: boolean;
  onToggle: () => void;
  children: ReactNode;
}) {
  const { t, i18n } = useTranslation();
  const { lot } = mapLot;
  const load = zoneLoad(lot);
  return (
    <section aria-labelledby={`lot-${lot.id}`} className="card animate-enter overflow-hidden">
      <h2 id={`lot-${lot.id}`}>
        <button
          type="button"
          aria-expanded={isOpen}
          onClick={onToggle}
          className="flex w-full items-center gap-3 p-3 text-left hover:translate-y-0! hover:bg-accent-soft/50 active:scale-100! sm:px-5 sm:py-4"
        >
          <OccupancyRing
            load={load}
            text={t('common.percent', { value: load })}
            className="size-13 text-xs"
          />
          <span className="grid min-w-0 flex-1">
            <span className="text-section font-bold">{zoneName(lot, i18n.language)}</span>
            <span className="text-sm text-fg-muted">
              <span className="font-semibold text-fg">{t('map.free', { count: lot.free })}</span>
              {lot.leaving_soon > 0 && ` · ${t('map.leaving', { count: lot.leaving_soon })}`}
            </span>
          </span>
          <Icon
            name="chevron"
            className={`size-5 text-fg-muted transition-transform duration-200 ${isOpen ? 'rotate-180' : ''}`}
          />
        </button>
      </h2>
      {isOpen && <div className="animate-enter border-t border-line">{children}</div>}
    </section>
  );
}

function SectionName({ zone }: { zone: Zone }) {
  const { t, i18n } = useTranslation();
  return (
    <>
      {t('map.zone', { code: zone.code })}
      <span className="font-normal text-fg-muted">
        {' '}
        · {zoneName(zone, i18n.language)} · {t('map.free', { count: zone.free })}
      </span>
    </>
  );
}

function Chance({ percent, label }: { percent: number; label: string }) {
  const { t } = useTranslation();
  return (
    <span role="img" aria-label={label} title={label} className="flex items-center gap-2">
      <span className="w-9 font-semibold">{t('common.percent', { value: percent })}</span>
      <span className="h-1.5 w-16 overflow-hidden rounded-full bg-line">
        <span
          className="block h-full rounded-full bg-accent transition-[width] duration-700 ease-soft starting:w-0!"
          style={{ width: `${percent}%` }}
        />
      </span>
    </span>
  );
}

interface ListProps {
  group: LotGroup;
  cells: (spot: Spot) => SpotCells;
  selectedId: number | null;
}

/** Every lot has the same column widths, so the columns are aligned over the whole page. */
function SpotTable({ group, cells, selectedId, time }: ListProps & { time: string }) {
  const { t } = useTranslation();
  const head = 'px-3 py-2.5 text-left font-semibold first:pl-5 last:pr-5';
  const cell = 'px-3 py-2 first:pl-5 last:pr-5';
  return (
    <table className="w-full table-fixed text-sm">
      <colgroup>
        <col className="w-[15%]" />
        <col className="w-[17%]" />
        <col className="w-[17%]" />
        <col className="w-[20%]" />
        <col className="w-[12%]" />
        <col className="w-[8%]" />
        <col className="w-[13%]" />
      </colgroup>
      <thead className="text-xs text-fg-muted">
        <tr>
          <th scope="col" className={head}>
            {t('list.spot')}
          </th>
          <th scope="col" className={head}>
            {t('spot.type')}
          </th>
          <th scope="col" className={head}>
            {t('spot.status')}
          </th>
          <th scope="col" className={head}>
            {t('list.chanceShort', { time })}
          </th>
          <th scope="col" className={`${head} text-right!`}>
            {t('list.price')}
          </th>
          <th scope="col" className={`${head} text-right!`}>
            {t('list.walk')}
          </th>
          <td className={head} />
        </tr>
      </thead>
      {group.sections.map(({ zone, spots }) => (
        <tbody key={zone.id}>
          <tr className="border-y border-line bg-surface">
            <th scope="rowgroup" colSpan={7} className="px-5 py-2 text-left font-bold">
              <SectionName zone={zone} />
            </th>
          </tr>
          {spots.map((spot) => {
            const { availability, price, walk, book } = cells(spot);
            return (
              <tr
                key={spot.id}
                className={`border-line transition-colors not-last:border-b hover:bg-accent-soft/60 ${spot.id === selectedId ? 'bg-accent-soft' : ''}`}
              >
                <th scope="row" className={`${cell} text-left font-bold`}>
                  {spot.code}
                </th>
                <td className={cell}>
                  <span className="flex items-center gap-1.5">
                    <TypeIcon type={spot.type} className="size-4 text-fg-muted" />
                    {t(`spot.types.${spot.type}`)}
                  </span>
                </td>
                <td className={cell}>
                  <StatusChip status={spot.status}>{t(`status.${spot.status}`)}</StatusChip>
                </td>
                <td className={cell}>{availability}</td>
                <td className={`${cell} text-right font-semibold`}>{price}</td>
                <td className={`${cell} text-right text-fg-muted`}>{walk}</td>
                <td className={cell}>
                  <div className="grid justify-end">{book}</div>
                </td>
              </tr>
            );
          })}
        </tbody>
      ))}
    </table>
  );
}

function SpotCards({ group, cells, selectedId, isWide }: ListProps & { isWide: boolean }) {
  const { t } = useTranslation();
  return (
    <div className="grid gap-4 p-3 sm:p-4">
      {group.sections.map(({ zone, spots }) => (
        <section key={zone.id} aria-labelledby={`section-${zone.id}`} className="grid gap-2">
          <h3 id={`section-${zone.id}`} className="text-sm font-bold">
            <SectionName zone={zone} />
          </h3>
          <ul className={`grid gap-2 ${isWide ? 'sm:grid-cols-2' : ''}`}>
            {spots.map((spot) => {
              const { availability, price, walk, book } = cells(spot);
              return (
                <li
                  key={spot.id}
                  className={`grid gap-2.5 rounded-control border p-3 text-sm transition-colors ${spot.id === selectedId ? 'border-accent bg-accent-soft' : 'border-line bg-surface'}`}
                >
                  <div className="flex items-center gap-2.5">
                    <span className="grid size-9 shrink-0 place-items-center rounded-chip bg-surface-raised">
                      <TypeIcon type={spot.type} className="size-4.5 text-fg-muted" />
                    </span>
                    <span className="grid min-w-0 flex-1 gap-0.5 leading-tight">
                      <span className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1">
                        <span className="text-base font-bold whitespace-nowrap">{spot.code}</span>
                        <StatusChip status={spot.status}>{t(`status.${spot.status}`)}</StatusChip>
                      </span>
                      <span className="text-xs text-fg-muted">
                        {t(`spot.types.${spot.type}`)} · {walk}
                      </span>
                    </span>
                  </div>
                  <div className="flex items-center justify-between gap-3">
                    <div className="grid min-w-0 gap-1">
                      <span className="font-semibold">{price}</span>
                      {availability}
                    </div>
                    {book}
                  </div>
                </li>
              );
            })}
          </ul>
        </section>
      ))}
    </div>
  );
}
