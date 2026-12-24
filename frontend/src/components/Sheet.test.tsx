import { fireEvent, render, screen } from '@testing-library/react';
import { beforeAll, describe, expect, it, vi } from 'vitest';
import '../i18n';
import { Sheet } from './Sheet';

const swipe = (distance: number) => {
  const header = screen.getByRole('heading').closest('header')!;
  fireEvent.pointerDown(header, { clientY: 100 });
  fireEvent.pointerMove(header, { clientY: 100 + distance });
  fireEvent.pointerUp(header, { clientY: 100 + distance });
};

describe('Sheet', () => {
  beforeAll(() => {
    Element.prototype.setPointerCapture = () => {}; // missing in jsdom
  });

  it('closes after a long swipe down, but not after a short one', () => {
    const onClose = vi.fn();
    render(
      <Sheet titleId="t" title={<h2 id="t">Spot</h2>} onClose={onClose}>
        text
      </Sheet>,
    );
    swipe(40);
    expect(onClose).not.toHaveBeenCalled();
    swipe(150);
    expect(onClose).toHaveBeenCalledOnce();
  });
});
