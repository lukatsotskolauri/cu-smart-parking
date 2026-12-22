"""The presentation simulator: scenarios played through the normal services.

scenarios.py   the five scenarios: demand over the day, closed sections, a lecture that ends
plan.py        the drivers of a run, drawn once, so that both policies see the same ones
engine.py      plays a plan minute by minute: bookings, check-ins, leaving soon, exits, payments
metrics.py     what the panel shows: loads, bookings per minute, distances, balance, accuracy
runner.py      the live run on the app's clock, and the reset to the state before it
compare.py     both policies on the same scenario, in a transaction that is rolled back

It runs on a day after the seeded history (``SIM_DAY``), so its cars never meet seeded ones.
The simulator is not an AI area itself: its drivers are served by the AI modules (search,
optimization, knowledge) or, for the comparison, by chance.
"""
