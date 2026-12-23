"""Simulated payments: nothing is ever charged and no card data reaches the server.

A booking costs its ``final_cost`` once it is over (check-out, no-show or cancellation). Before
that a driver pays the estimate in advance: with the booking or before the check-in. Whatever was
paid beyond the final cost is refunded at once; what is missing stays due until the driver pays it.
"""

from collections import defaultdict
from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError, ErrorKey
from app.models import Booking, BookingStatus, Payment, PaymentStatus
from app.services.pricing import Cost

ZERO = Decimal("0.00")


def net_paid(payments: list[Payment]) -> Decimal:
    signed = (p.amount if p.status == PaymentStatus.SIMULATED_PAID else -p.amount for p in payments)
    return sum(signed, ZERO)


def payments_of(session: Session, booking_ids: list[int]) -> dict[int, list[Payment]]:
    found: dict[int, list[Payment]] = defaultdict(list)
    if booking_ids:
        query = select(Payment).where(Payment.booking_id.in_(booking_ids)).order_by(Payment.id)
        for payment in session.scalars(query):
            found[payment.booking_id].append(payment)
    return found


def due(booking: Booking, payments: list[Payment], estimate: Cost | None) -> Decimal:
    """What the driver still has to pay: the ``estimate`` before the check-in, nothing while the
    car is parked, and the final cost once the booking is over."""
    if booking.final_cost is not None:
        cost = booking.final_cost
    elif booking.status == BookingStatus.BOOKED and estimate is not None:
        cost = estimate.total
    else:
        return ZERO
    return max(cost - net_paid(payments), ZERO)


def record(
    session: Session, booking: Booking, amount: Decimal, when: datetime, *, prepay: bool = False
) -> Payment:
    payment = Payment(
        booking_id=booking.id,
        user_id=booking.user_id,
        amount=amount,
        status=PaymentStatus.SIMULATED_PAID,
        is_prepayment=prepay,
        created_at=when,
    )
    session.add(payment)
    return payment


def settle(session: Session, booking: Booking, cost: Cost, when: datetime) -> None:
    """Fix the final cost and refund what was paid in advance beyond it."""
    booking.final_cost = cost.total
    booking.cost_breakdown = cost.model_dump(mode="json")
    session.flush()
    paid = net_paid(payments_of(session, [booking.id])[booking.id])
    if paid > cost.total:
        session.add(
            Payment(
                booking_id=booking.id,
                user_id=booking.user_id,
                amount=paid - cost.total,
                status=PaymentStatus.SIMULATED_REFUNDED,
                created_at=when,
            )
        )


def pay_due(session: Session, booking: Booking, estimate: Cost | None, when: datetime) -> Payment:
    """The simulated payment of what is due. The caller has locked the booking."""
    amount = due(booking, payments_of(session, [booking.id])[booking.id], estimate)
    if amount <= 0:
        raise AppError(409, ErrorKey.NOTHING_TO_PAY)
    return record(session, booking, amount, when, prepay=booking.final_cost is None)
