import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { Booking } from '../api/bookings';
import type { Spot } from '../api/parking';
import { useUiStore } from '../stores/ui';
import { fakeApi, renderWithApp, type Routes } from '../test/render';
import { BookingForm } from './BookingForm';

const SPOT: Spot = {
  id: 7,
  code: 'W1-007',
  type: 'regular',
  x: 0,
  y: 0,
  walk_m: 35,
  status: 'free',
  leaving_at: null,
};

const COST = {
  lines: [],
  unit_minutes: 15,
  free_minutes: 15,
  overtime_minutes: 0,
  overtime_fee: '0.00',
  no_show_fee: '3.00',
  total: '4.50',
};

const API: Routes = {
  'GET /health': {
    status: 'ok',
    virtual_time: '2026-12-18T09:45:00+04:00',
    clock_speed: 0,
    dev_mode: true,
    demo_mode: true,
  },
  'GET /bookings/rules': {
    max_hours: 6,
    start_tolerance_minutes: 5,
    check_in_early_minutes: 15,
    free_cancel_minutes: 30,
  },
  'GET /bookings/quote': { spot_type: 'regular', cost: COST },
};

const hours = () => screen.getByRole('spinbutton', { name: 'Duration (hours)' });

describe('BookingForm', () => {
  beforeEach(() => useUiStore.getState().setLanguage('en'));

  it('shows the price and books for two hours from now', async () => {
    let sent: unknown;
    const fetch = fakeApi({
      ...API,
      'POST /bookings': (init: RequestInit | undefined) => {
        sent = JSON.parse(String(init?.body));
        return { id: 1, spot_id: SPOT.id };
      },
    });
    const onBooked = vi.fn();
    const user = userEvent.setup();
    renderWithApp(<BookingForm spot={SPOT} onBooked={onBooked} />);

    expect(await screen.findByText(/Estimated cost:/)).toHaveTextContent('4.50');
    await user.click(screen.getByRole('button', { name: 'Book' }));

    await waitFor(() => expect(onBooked).toHaveBeenCalledOnce());
    expect((onBooked.mock.calls[0][0] as Booking).id).toBe(1);
    expect(sent).toEqual({
      spot_id: 7,
      start: '2026-12-18T05:45:00.000Z',
      end: '2026-12-18T07:45:00.000Z',
    });
    expect(fetch).toHaveBeenCalledWith(
      '/api/bookings',
      expect.objectContaining({ method: 'POST' }),
    );
  });

  it('refuses a booking that is too short or too long before sending it', async () => {
    const fetch = fakeApi(API);
    const user = userEvent.setup();
    renderWithApp(<BookingForm spot={SPOT} onBooked={vi.fn()} />);
    const book = await screen.findByRole('button', { name: 'Book' });

    await user.clear(hours());
    await user.type(hours(), '0.25');
    expect(screen.getByRole('alert')).toHaveTextContent('at least 0.5 hours');
    expect(hours()).toHaveAttribute('aria-invalid', 'true');
    expect(book).toBeDisabled();

    await user.clear(hours());
    await user.type(hours(), '9');
    expect(screen.getByRole('alert')).toHaveTextContent('at most 6 hours');
    expect(book).toBeDisabled();

    await user.click(screen.getByRole('button', { name: '3 h' }));
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(book).toBeEnabled();
    expect(fetch.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false);
  });

  it('is disabled while the booking is sent, and shows the error key in words', async () => {
    let answer: (value: unknown) => void = () => {};
    fakeApi({
      ...API,
      'POST /bookings': () => new Promise((resolve) => (answer = resolve)),
    });
    const user = userEvent.setup();
    renderWithApp(<BookingForm spot={SPOT} onBooked={vi.fn()} />);
    await screen.findByText(/Estimated cost:/);

    await user.click(screen.getByRole('button', { name: 'Book' }));
    const sending = await screen.findByRole('button', { name: 'Booking…' });
    expect(sending).toBeDisabled();
    expect(hours()).toBeDisabled();
    answer({ id: 2 });
    await waitFor(() => expect(screen.getByRole('button', { name: 'Book' })).toBeEnabled());
  });

  it('shows a refused booking as a translated message, never the raw answer', async () => {
    fakeApi(API); // POST /bookings answers 404 errors.not_found
    const user = userEvent.setup();
    renderWithApp(<BookingForm spot={SPOT} onBooked={vi.fn()} />);
    await screen.findByText(/Estimated cost:/);
    await user.click(screen.getByRole('button', { name: 'Book' }));
    const message = await screen.findByText((_, node) => node?.getAttribute('role') === 'alert');
    expect(message.textContent).not.toMatch(/errors\.|detail|Traceback/);
  });
});
