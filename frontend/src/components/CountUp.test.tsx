import { render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { CountUp } from './CountUp';

describe('CountUp', () => {
  it('starts at zero with the same format, and ends at the real text', async () => {
    const { container } = render(<CountUp text="9,50 ₾" />);
    expect(container.querySelector('[aria-hidden]')).toHaveTextContent('0,00 ₾');
    // Screen readers get the real value from the start.
    expect(screen.getByText('9,50 ₾')).toBeInTheDocument();
    await waitFor(() => expect(container.textContent).toBe('9,50 ₾'), { timeout: 3000 });
  });

  it('does not count when the system asks for less motion', () => {
    vi.spyOn(window, 'matchMedia').mockReturnValue({ matches: true } as MediaQueryList);
    const { container } = render(<CountUp text="5 / 7" />);
    expect(container.textContent).toBe('5 / 7');
    vi.restoreAllMocks();
  });
});
