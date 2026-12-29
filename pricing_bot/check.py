"""Compare the market with the real matches in the log.

Replay: play the logged player's prices against the logged rival prices, with new customers.
One day ahead: start each day from the logged stock and predict that day only. This measures the
demand numbers alone, because the stock can't drift away from the log.
"""

import argparse

import numpy as np

from pricing_bot import log
from pricing_bot.market import Demand, Market, replay_rival
from pricing_bot.run import play

PARTS = 5  # the season is reported in five parts of 20 days


def replay(matches, market, repeats, seed=1):
    """Return average replayed sales, shape (competitions, seasons, days)."""
    sales = np.zeros(matches.sales.shape)
    for i, prices in enumerate(matches.prices):

        def p(season, day, *_):
            return prices[season - 1, min(day, log.DAYS) - 1], None

        rival = replay_rival(matches.rival_prices[i], matches.rival_open[i])
        for repeat in range(repeats):
            result = play(p, market, rival, log.SEASONS, seed=[seed, i, repeat])
            sales[i] += result.sales / repeats
    return sales


def one_day_ahead(matches, demand):
    """Return expected sales of each day, given the logged prices and the logged stock."""
    rival_prices = np.where(matches.rival_open, matches.rival_prices, np.inf)
    days = np.arange(1, log.DAYS + 1)
    mean = demand.expected_sales(days, log.DAYS, matches.prices, rival_prices)
    # The average of min(wanted, stock) is the sum of P(wanted > k) for every k below the stock.
    total, chance, at_most = np.zeros(mean.shape), np.exp(-mean), 0.0
    for k in range(25):  # more than 25 customers in a day almost never happens
        at_most = at_most + chance
        total += np.where(matches.stock_left > k, 1 - at_most, 0)
        chance = chance * mean / (k + 1)
    return total


def report(matches, demand, repeats):
    replayed = replay(matches, Market(demand), repeats)
    ahead = one_day_ahead(matches, demand)

    def revenue(sales):
        return (matches.prices * sales).sum(axis=2)  # shape (competitions, seasons)

    real, again, daily = revenue(matches.sales), revenue(replayed), revenue(ahead)
    # Matches share part of their luck in the same season, so treat each season as one sample.
    gap = (again - real).mean(axis=0)
    margin = 1.96 * gap.std(ddof=1) / np.sqrt(len(gap)) / real.mean()

    def line(name, rows):
        r, a, d = real[rows].mean(), again[rows].mean(), daily[rows].mean()
        print(f"{name:26s} {r:8,.0f} {a:8,.0f} {a / r - 1:+8.1%} {d / r - 1:+14.1%}")

    print(f"{'revenue per season':26s} {'real':>8s} {'replay':>8s} {'error':>8s} {'one day ahead':>14s}")
    line(f"all {len(matches.ids)} competitions", slice(None))
    for opponent in np.unique(matches.opponents):
        rows = matches.opponents == opponent
        line(f"  {opponent} ({rows.sum()})", rows)
    print(f"95% interval of the replay error: ±{margin:.1%}")

    print(f"\n{'seats sold per season':26s} {'real':>8s} {'replay':>8s} {'error':>8s} {'one day ahead':>14s}")
    length = log.DAYS // PARTS
    parts = [slice(i * length, (i + 1) * length) for i in range(PARTS)]
    for part in [slice(0, log.DAYS), *parts]:
        r, a, d = (s[:, :, part].sum(axis=2).mean() for s in (matches.sales, replayed, ahead))
        name = f"days {part.start + 1}-{part.stop}"
        print(f"{name:26s} {r:8.1f} {a:8.1f} {a / r - 1:+8.1%} {d / r - 1:+14.1%}")
    return again.mean() / real.mean() - 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", help=f"path of the competition CSV (or set {log.LOG_VARIABLE})")
    parser.add_argument("--held-out", action="store_true", help="use the 13 held-out competitions")
    parser.add_argument("--repeats", type=int, default=4, help="replays of each competition")
    args = parser.parse_args()
    matches = log.load(args.log)
    training, held_out = log.split(matches.ids)
    error = report(matches.pick(held_out if args.held_out else training), Demand.load(), args.repeats)
    print(f"\nmain check (within 5%): {'PASS' if abs(error) <= 0.05 else 'FAIL'}, {error:+.1%}")


if __name__ == "__main__":
    main()
