import type { ReactNode } from 'react';
import { CountUp } from '../components/CountUp';

export function Card({
  title,
  badge,
  children,
}: {
  title: string;
  badge?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="card grid min-w-0 content-start gap-3 p-4 sm:p-5">
      <h2 className="flex flex-wrap items-center gap-2 text-section font-bold">
        {title} {badge}
      </h2>
      {children}
    </section>
  );
}

export function Stat({ label, value, big }: { label: string; value: string; big?: boolean }) {
  return (
    <div className="rounded-control bg-surface px-3 py-2">
      <dt className="text-xs text-fg-muted">{label}</dt>
      <dd className={`font-bold tabular-nums ${big ? 'text-2xl' : 'text-base'}`}>
        <CountUp text={value} />
      </dd>
    </div>
  );
}

export const INPUT = 'min-h-11 w-full min-w-0 rounded-control border border-line bg-surface px-2';
