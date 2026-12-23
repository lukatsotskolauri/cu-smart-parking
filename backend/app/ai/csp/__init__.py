"""Constraint satisfaction: assigns a batch of booking requests to spots.

solver.py          backtracking + MRV + forward checking, for any "all neighbours differ" problem
zone_balancing.py  variables, domains and constraints of the parking lot

AI area: Optimization
"""

from app.ai.csp.solver import Stats, solve
from app.ai.csp.zone_balancing import ParkingSpot, Period, Plan, Request, ZoneBalancer

__all__ = ["ParkingSpot", "Period", "Plan", "Request", "Stats", "ZoneBalancer", "solve"]
