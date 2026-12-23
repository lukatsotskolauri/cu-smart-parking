import type { ReactNode } from 'react';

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
    <section className="grid content-start gap-2 rounded-xl border border-line bg-surface-raised p-3 sm:p-4">
      <h2 className="flex flex-wrap items-center gap-2 font-bold">
        {title} {badge}
      </h2>
      {children}
    </section>
  );
}

export function Stat({ label, value, big }: { label: string; value: string; big?: boolean }) {
  return (
    <div className="rounded-lg border border-line px-2.5 py-1.5">
      <dt className="text-xs text-fg-muted">{label}</dt>
      <dd className={`font-bold tabular-nums ${big ? 'text-xl' : ''}`}>{value}</dd>
    </div>
  );
}

export const INPUT = 'min-h-11 w-full min-w-0 rounded-lg border border-line bg-surface px-2';
