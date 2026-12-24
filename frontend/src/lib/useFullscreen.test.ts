import { act, fireEvent, renderHook } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { useFullscreen } from './useFullscreen';

// jsdom has no Fullscreen API, like an iPhone: the page itself is covered.
describe('useFullscreen', () => {
  it('opens, keeps the covered page out of reach, and closes with Esc', () => {
    const bar = document.body.appendChild(document.createElement('header'));
    bar.dataset.appChrome = '';
    const { result } = renderHook(() => useFullscreen());
    expect(result.current.isFull).toBe(false);
    act(() => result.current.enter());
    expect(result.current.isFull).toBe(true);
    expect(bar).toHaveAttribute('inert');
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(result.current.isFull).toBe(false);
    expect(bar).not.toHaveAttribute('inert');
    bar.remove();
  });
});
