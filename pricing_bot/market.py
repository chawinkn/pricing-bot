"""The simulated market: who comes to buy, what they pay, and what the rival does.

Every day a random number of customers arrive. Each customer has a private value for a seat from
you and a separate value for a seat from the rival. The customer buys the seat with the larger
gain (value minus price), or nothing if neither gain is above zero.
"""

import json
from dataclasses import dataclass
from math import erf, sqrt
from pathlib import Path

import numpy as np

DEMAND_FILE = Path(__file__).with_name("demand.json")

# Lookup table for the normal distribution function, because NumPy doesn't have one.
_Z = np.linspace(-9, 9, 3601)
_CDF = np.array([(1 + erf(z / sqrt(2))) / 2 for z in _Z])
# Points and weights for a numerical integral from 0 to 1.
_X, _W = np.polynomial.legendre.leggauss(12)
_X, _W = (_X + 1) / 2, _W / 2


def normal_cdf(z):
    return np.interp(z, _Z, _CDF)


@dataclass(frozen=True)
class Demand:
    arrivals_start: float  # average customers on the first day
    arrivals_end: float  # average customers on the last day, with a straight line between
    value_mean: float  # average amount that a customer is willing to pay
    value_sd: float  # spread of that amount between customers

    @classmethod
    def load(cls, path=DEMAND_FILE):
        return cls(**json.loads(Path(path).read_text()))

    def arrivals(self, day, days):
        progress = (day - 1) / max(days - 1, 1)
        return self.arrivals_start + (self.arrivals_end - self.arrivals_start) * progress

    def draw_values(self, rng, day, days, customers):
        """Draw what each customer would pay you (column 0) and the rival (column 1)."""
        return rng.normal(self.value_mean, self.value_sd, size=(customers, 2))

    def chance_to_buy(self, price, rival_price=np.inf):
        """Chance that one customer buys from you. An infinite rival price means no rival.

        This is the integral, over customers who value your seat above its price, of the chance
        that the rival's seat gives them a smaller gain. It has no random numbers, so the fit
        and the tests use it. The market itself draws customers.
        """
        mine = (np.asarray(price, float) - self.value_mean) / self.value_sd
        mine = np.minimum(mine, 9.0)  # so that an infinite price gives zero
        rival = (np.asarray(rival_price, float) - self.value_mean) / self.value_sd
        low = np.maximum(mine, -6.0)
        width = np.maximum(6.0 - low, 0.0)
        total = 0.0
        for x, weight in zip(_X, _W):
            value = low + width * x
            density = np.exp(-(value**2) / 2) / sqrt(2 * np.pi)
            total = total + weight * width * density * normal_cdf(value - mine + rival)
        return total

    def expected_sales(self, day, days, price, rival_price=np.inf):
        """Average seats wanted from you in one day, before the stock limit."""
        return self.arrivals(day, days) * self.chance_to_buy(price, rival_price)


@dataclass(frozen=True)
class Market:
    demand: Demand
    stock: int = 80  # seats for you, and the same number for the rival
    days: int = 100

    def sell_one_day(self, rng, day, price, rival_price):
        """Return the seats wanted from you and from the rival, as two arrays.

        Use np.inf as the price of a closed seller. The prices can also be arrays, to try several
        prices on the same customers.
        """
        customers = rng.poisson(self.demand.arrivals(day, self.days))
        # Draw both values even without a rival, so that a seed always gives the same customers.
        values = self.demand.draw_values(rng, day, self.days, customers)
        gain = values[:, :1] - price
        rival_gain = values[:, 1:] - rival_price
        from_me = (gain > 0) & (gain >= rival_gain)
        from_rival = (rival_gain > 0) & (rival_gain > gain)
        return from_me.sum(axis=0), from_rival.sum(axis=0)


# A rival is a function: (season, day, your_last_price, rival_stock_left) -> (price, is_open).
# `your_last_price` is None on day 1. No rival at all is `None`.


def undercut_rival(by=1.0, start=65.0, floor=5.0, percent=0.0):
    """A rival that sets your last price minus `by` and `percent`, but never less than `floor`."""

    def rival(season, day, your_last_price, stock_left):
        if your_last_price is None:
            return start, stock_left > 0
        price = np.round(your_last_price * (1 - percent / 100) - by, 2)
        return np.maximum(price, floor), stock_left > 0

    return rival


def copy_rival(start=65.0):
    """A rival that sets your last price."""
    return undercut_rival(by=0.0, start=start, floor=0.0)


def fixed_rival(price):
    """A rival that never changes its price."""

    def rival(season, day, your_last_price, stock_left):
        return price, stock_left > 0

    return rival


def replay_rival(prices, is_open):
    """A rival that repeats logged prices. Both arrays have the shape (seasons, days)."""

    def rival(season, day, your_last_price, stock_left):
        return float(prices[season - 1, day - 1]), bool(is_open[season - 1, day - 1])

    return rival
