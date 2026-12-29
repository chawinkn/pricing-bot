"""Fit the four demand numbers to the training competitions and save them in demand.json."""

import argparse
import json
from dataclasses import asdict

import numpy as np

from pricing_bot import log
from pricing_bot.market import DEMAND_FILE, Demand


def fit(day, days, price, rival_price, sales, start=Demand(3.0, 3.0, 60.0, 15.0), steps=30):
    """Find the numbers that make the observed sales most likely, if sales are Poisson.

    Each step measures how expected sales react to a small change of each number, then moves all
    four numbers together (Fisher scoring).
    """
    numbers = np.array(list(asdict(start).values()))

    def expected(numbers):
        return np.maximum(Demand(*numbers).expected_sales(day, days, price, rival_price), 1e-9)

    for _ in range(steps):
        now = expected(numbers)
        slopes = np.array([(expected(numbers + nudge) - now) / 1e-3 for nudge in np.eye(4) * 1e-3])
        step = np.linalg.solve((slopes / now) @ slopes.T, slopes @ (sales / now - 1))
        numbers = numbers + step
        if np.abs(step).max() < 1e-4:
            return Demand(*(round(float(n), 4) for n in numbers))
    raise RuntimeError("the fit did not settle")


def fit_matches(matches):
    # With only a few seats left, sales are cut off by the stock and say less about demand.
    enough = matches.stock_left > 5
    day = np.broadcast_to(np.arange(1, log.DAYS + 1), enough.shape)
    rival_price = np.where(matches.rival_open, matches.rival_prices, np.inf)
    return fit(
        day[enough],
        log.DAYS,
        matches.prices[enough],
        rival_price[enough],
        matches.sales[enough],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", help=f"path of the competition CSV (or set {log.LOG_VARIABLE})")
    args = parser.parse_args()
    matches = log.load(args.log)
    training, _ = log.split(matches.ids)
    demand = fit_matches(matches.pick(training))
    DEMAND_FILE.write_text(json.dumps(asdict(demand), indent=2) + "\n")
    print(f"fitted on {len(training)} competitions: {demand}")


if __name__ == "__main__":
    main()
