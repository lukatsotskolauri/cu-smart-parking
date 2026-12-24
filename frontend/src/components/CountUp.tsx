import { useEffect, useState } from 'react';
import { prefersReducedMotion } from '../lib/motion';

const DURATION_MS = 700;
const NUMBER = /\d+(?:[.,]\d+)?/g;

/** Every number of the text times `share`, with the same decimals and decimal sign. */
function scale(text: string, share: number): string {
  return text.replace(NUMBER, (number) => {
    const sign = number.includes(',') ? ',' : '.';
    const decimals = number.split(sign)[1]?.length ?? 0;
    return (Number(number.replace(',', '.')) * share).toFixed(decimals).replace('.', sign);
  });
}

/** A text whose numbers count up when it first appears; later changes show at once. */
export function CountUp({ text }: { text: string }) {
  const [share, setShare] = useState(() => (prefersReducedMotion() ? 1 : 0));

  useEffect(() => {
    if (prefersReducedMotion()) return;
    let start: number | undefined;
    let frame = requestAnimationFrame(function step(now) {
      const time = Math.min(1, (now - (start ??= now)) / DURATION_MS);
      setShare(1 - (1 - time) ** 3);
      if (time < 1) frame = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(frame);
  }, []);

  if (share === 1) return text;
  return (
    <>
      <span aria-hidden="true">{scale(text, share)}</span>
      <span className="sr-only">{text}</span>
    </>
  );
}
