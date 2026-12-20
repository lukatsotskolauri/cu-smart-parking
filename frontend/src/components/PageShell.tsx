import type { ReactNode } from 'react';

/** Scrolling page with a title; the map page has its own full-height layout. */
export function PageShell({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="mx-auto grid max-w-5xl gap-4 px-4 py-6 sm:px-6">
      <h1 className="text-2xl font-bold">{title}</h1>
      {children}
    </div>
  );
}
