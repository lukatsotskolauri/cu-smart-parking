import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import type { Booking } from '../api/bookings';
import { BookingsPage } from '../pages/BookingsPage';
import { useSessionStore, type User } from '../stores/session';
import { useUiStore } from '../stores/ui';
import { fakeApi, renderWithApp, type Routes } from '../test/render';

const COST = {
  lines: [],
  unit_minutes: 15,
  free_minutes: 15,
  overtime_minutes: 0,
  overtime_fee: '0.00',
  no_show_fee: '0.00',
  total: '4.05',
};
const PAYMENT = { id: 77, amount: '4.05', status: 'simulated_paid', is_prepayment: true };
const BOOKING = {
  id: 1,
  spot_id: 7,
  spot_code: 'W1-007',
  start: '2026-12-18T09:45:00+04:00',
  end: '2026-12-18T11:45:00+04:00',
  status: 'booked',
  check_in_deadline: '2026-12-18T10:00:00+04:00',
  estimated_cost: COST,
  final_cost: null,
  paid: '0.00',
  due: '4.05',
  payments: [],
} as unknown as Booking;

const PAID = { ...BOOKING, paid: '4.05', due: '0.00', payments: [PAYMENT] };

const api = (extra: Routes, booking: unknown = BOOKING): Routes => ({
  'GET /health': {
    status: 'ok',
    virtual_time: '2026-12-18T09:45:00+04:00',
    clock_speed: 0,
    dev_mode: true,
  },
  'GET /bookings/rules': { max_hours: 6, check_in_early_minutes: 15, free_cancel_minutes: 30 },
  'GET /bookings/me': [booking],
  ...extra,
});
const posts = (fetch: ReturnType<typeof fakeApi>) =>
  fetch.mock.calls.filter(([, init]) => init?.method === 'POST');

describe('paying before the check-in', { timeout: 20_000 }, () => {
  beforeAll(() => {
    // jsdom has no modal dialogs.
    HTMLDialogElement.prototype.showModal = function () {
      this.open = true;
    };
  });
  beforeEach(() => {
    useUiStore.getState().setLanguage('en');
    useSessionStore.getState().signIn('token', { id: 1, role: 'student' } as User);
  });

  const fillCard = async (user: ReturnType<typeof userEvent.setup>) => {
    await user.type(screen.getByLabelText('Card number'), '4242424242424242');
    await user.type(screen.getByLabelText('Name on card'), 'Nino B');
    await user.type(screen.getByLabelText('Expiry'), '1230');
    await user.type(screen.getByLabelText('CVC', { selector: 'input' }), '987');
  };

  it('checks the card, pays, checks in, and never sends the card', async () => {
    const fetch = fakeApi(
      api({
        'POST /bookings/1/pay': { payment: PAYMENT, booking: PAID },
        'POST /bookings/1/check-in': { ...PAID, status: 'checked_in' },
      }),
    );
    const user = userEvent.setup();
    renderWithApp(<BookingsPage />);
    await user.click(await screen.findByRole('button', { name: 'Pay and check in' }));

    const pay = screen.getByRole('button', { name: 'Pay 4.05 ₾' });
    await user.click(pay);
    expect(screen.getByText('Enter all 16 digits.')).toBeInTheDocument();
    expect(posts(fetch)).toHaveLength(0);

    await fillCard(user);
    expect(screen.getByLabelText('Card number')).toHaveValue('4242 4242 4242 4242');
    await user.click(pay);
    expect(screen.getByRole('button', { name: 'Processing…' })).toBeDisabled();
    expect(await screen.findByText('#77', {}, { timeout: 4000 })).toBeInTheDocument();
    expect(await screen.findByText('You are checked in at spot W1-007.')).toBeInTheDocument();

    const sent = posts(fetch);
    expect(sent.map(([url]) => String(url))).toEqual([
      '/api/bookings/1/pay',
      '/api/bookings/1/check-in',
    ]);
    expect(JSON.stringify(sent)).not.toMatch(/4242|987|Nino/);
  });

  it('keeps the receipt if the check-in is refused', async () => {
    fakeApi(api({ 'POST /bookings/1/pay': { payment: PAYMENT, booking: PAID } }));
    const user = userEvent.setup();
    renderWithApp(<BookingsPage />);
    await user.click(await screen.findByRole('button', { name: 'Pay and check in' }));
    await fillCard(user);
    await user.click(screen.getByRole('button', { name: 'Pay 4.05 ₾' }));
    expect(await screen.findByText('#77', {}, { timeout: 4000 })).toBeInTheDocument();
    expect((await screen.findAllByRole('alert'))[0]).toHaveTextContent('Not found.');
  });

  it('checks in at once if the booking is paid', async () => {
    const checkIn = vi.fn(() => ({ ...PAID, status: 'checked_in' }));
    fakeApi(api({ 'POST /bookings/1/check-in': checkIn }, PAID));
    const user = userEvent.setup();
    renderWithApp(<BookingsPage />);
    await user.click(await screen.findByRole('button', { name: 'Check in' }));
    await waitFor(() => expect(checkIn).toHaveBeenCalledOnce());
  });
});
