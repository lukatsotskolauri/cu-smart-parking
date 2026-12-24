import type { ReactNode } from 'react';

/** Scrolling page with a title; the map page has its own full-height layout. */
export function PageShell({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="stagger mx-auto grid max-w-5xl gap-4 px-4 py-6 sm:gap-5 sm:px-6">
      <h1 className="text-page font-bold tracking-tight">{title}</h1>
      {children}
    </div>
  );
}
