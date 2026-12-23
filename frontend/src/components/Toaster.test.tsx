import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import { bookingCalls, useBookingAction, usePayment } from '../api/bookings';
import { useUiStore } from '../stores/ui';
import { fakeApi, renderWithApp } from '../test/render';
import { Toaster } from './Toaster';

function Buttons() {
  const action = useBookingAction();
  const payment = usePayment();
  return (
    <>
      <button onClick={() => action.mutate(bookingCalls.checkIn(1))}>in</button>
      <button onClick={() => action.mutate(bookingCalls.cancel(1))}>cancel</button>
      <button onClick={() => payment.mutate(1)}>pay</button>
      <Toaster />
    </>
  );
}

const BOOKING = { id: 1, spot_code: 'W1-007', payments: [{ amount: '4.50' }] };

describe('Toaster', () => {
  beforeEach(() => useUiStore.getState().setLanguage('en'));

  it('says what worked, and can be closed', async () => {
    fakeApi({ 'POST /bookings/1/check-in': BOOKING });
    const user = userEvent.setup();
    renderWithApp(<Buttons />);
    await user.click(screen.getByRole('button', { name: 'in' }));
    expect(await screen.findByText('You are checked in at spot W1-007.')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Close' }));
    expect(screen.queryByText(/checked in/)).not.toBeInTheDocument();
  });

  it('leaves a payment to the receipt of the payment screen', async () => {
    fakeApi({ 'POST /bookings/1/pay': { payment: {}, booking: BOOKING } });
    const user = userEvent.setup();
    renderWithApp(<Buttons />);
    await user.click(screen.getByRole('button', { name: 'pay' }));
    await user.click(screen.getByRole('button', { name: 'in' })); // fails, so its toast comes last
    const toasts = screen.getByRole('status', { name: 'Messages' });
    await waitFor(() => expect(toasts).not.toBeEmptyDOMElement());
    expect(toasts).toHaveTextContent('Not found.');
    expect(toasts).not.toHaveTextContent('4.50');
  });

  it('shows an error in words', async () => {
    fakeApi({}); // everything answers 404 errors.not_found
    const user = userEvent.setup();
    renderWithApp(<Buttons />);
    await user.click(screen.getByRole('button', { name: 'cancel' }));
    const toasts = screen.getByRole('status', { name: 'Messages' });
    await waitFor(() => expect(toasts).not.toBeEmptyDOMElement());
    expect(toasts.textContent).not.toMatch(/errors\./);
  });
});
