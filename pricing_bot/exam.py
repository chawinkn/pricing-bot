"""The exam: play an engine in many markets that it has never seen.

Every setting below was frozen before the engine was written. The engine sees only the arguments
of `p(...)`. It never gets a market's settings, its kind of customer, or its kind of rival.

Each market has 80 seats and 100 days, and draws these settings evenly from a range:
- Average value of a seat to a customer: $35 to $85.
- Spread of the values (standard deviation): 20% to 35% of the average.
- Customers in a season: 200 to 500.
- Arrivals on the last day divided by arrivals on the first day: 1 to 2.
- Rival: none, $1 below your last price, 10% below it, a copy of it, or one fixed price at 70% to
  120% of the average value. A rival that follows your price starts each season at $65.

Every second market has two groups of customers instead of one:
- Tourists value a seat less than the average, and business travelers more, both by the same 15%
  to 35%. The spread is a share of the group's own average.
- Business travelers are 10% to 30% of the customers on the first day and 70% to 90% on the last
  day, with a straight line between.
"""

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")  # NumPy reads this when it loads: one CPU per market

import argparse
import resource
import time
from dataclasses import dataclass
from functools import partial
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from pricing_bot.baselines import copy_last_price
from pricing_bot.market import Demand, Market, copy_rival, fixed_rival, undercut_rival
from pricing_bot.run import load_engine, play

ENGINE_FILE = Path(__file__).with_name("engine.py")
PROCESSES = 2
RIVALS = ["none", "$1 below", "10% below", "copies", "fixed price"]
PRICES = np.arange(10, 151)  # the single prices to choose from, in dollars
SEASON_BLOCKS = [(1, 1), (2, 5), (6, 20), (21, 100)]

# The single price with the highest total revenue over 400 practice markets: `--tune`, seed 99.
ONE_PRICE = 60


@dataclass(frozen=True)
class TwoGroups(Demand):
    """Tourists come early and pay less, and business travelers come late and pay more."""

    gap: float  # how far each group's average value is from `value_mean`, as a share of it
    business_start: float  # share of business travelers on the first day
    business_end: float  # share of business travelers on the last day

    def draw_values(self, rng, day, days, customers):
        progress = (day - 1) / max(days - 1, 1)
        share = self.business_start + (self.business_end - self.business_start) * progress
        is_business = rng.random(customers) < share
        level = np.where(is_business, 1 + self.gap, 1 - self.gap)[:, None]
        return level * rng.normal(self.value_mean, self.value_sd, size=(customers, 2))


def make_market(seed, number):
    """Return (market, rival function, kind of rival, whether it has two groups)."""
    rng = np.random.default_rng([seed, number])
    average = rng.uniform(35, 85)
    spread = average * rng.uniform(0.20, 0.35)
    customers = rng.uniform(200, 500)
    growth = rng.uniform(1, 2)
    kind = RIVALS[rng.integers(len(RIVALS))]
    rival_level = rng.uniform(0.70, 1.20)
    groups = rng.uniform(0.15, 0.35), rng.uniform(0.10, 0.30), rng.uniform(0.70, 0.90)

    days = 100
    first_day = customers / days * 2 / (1 + growth)
    settings = first_day, first_day * growth, average, spread
    two_groups = number % 2 == 1
    demand = TwoGroups(*settings, *groups) if two_groups else Demand(*settings)
    rival = {
        "none": None,
        "$1 below": undercut_rival(by=1),
        "10% below": undercut_rival(by=0, percent=10),
        "copies": copy_rival(),
        "fixed price": fixed_rival(round(average * rival_level, 2)),
    }[kind]
    return Market(demand, stock=80, days=days), rival, kind, two_groups


def play_fixed_prices(prices, market, rival, seasons, seed):
    """Return the revenue of several fixed prices, shape (seasons, prices).

    The result is the same as one `play` for each price, but this is much faster, because all the
    prices meet the same customers in one run.
    """
    rng = np.random.default_rng(seed)
    revenue = np.zeros((seasons, len(prices)))
    for season in range(1, seasons + 1):
        stock = np.full(len(prices), market.stock)
        rival_stock = stock.copy()
        for day in range(1, market.days + 1):
            rival_price = np.inf
            if rival is not None:
                rival_price, is_open = rival(season, day, prices if day > 1 else None, rival_stock)
                rival_price = np.where(is_open, rival_price, np.inf)
            my_price = np.where(stock > 0, prices, np.inf)
            wanted, rival_wanted = market.sell_one_day(rng, day, my_price, rival_price)
            sold = np.minimum(wanted, stock)
            stock -= sold
            rival_stock -= np.minimum(rival_wanted, rival_stock)
            revenue[season - 1] += sold * prices
    return revenue


def examine(number, engine_file, seed, seasons):
    """Play one market. Return its kind, the revenue of each player, and the engine's time."""
    market, rival, kind, two_groups = make_market(seed, number)
    customers = [seed, number, 1]  # every player meets the same customers

    p = load_engine(engine_file)  # loaded again for each market, so it can't remember the last one
    seconds = []

    def timed(*args):
        start = time.perf_counter()
        answer = p(*args)
        seconds.append(time.perf_counter() - start)
        return answer

    engine = play(timed, market, rival, seasons, customers).revenue
    fixed = play_fixed_prices(PRICES, market, rival, seasons, customers)
    copy = np.full(seasons, np.nan)
    if rival is not None:
        copy = play(copy_last_price(), market, rival, seasons, customers).revenue
    return {
        "rival": kind,
        "two_groups": two_groups,
        "engine": engine,
        "one price": fixed[:, list(PRICES).index(ONE_PRICE)],
        "copy": copy,
        "hindsight": fixed[:, fixed.mean(axis=0).argmax()],
        "seconds": (np.mean(seconds), np.max(seconds)),
        "megabytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
    }


def difference(engine, other):
    """Compare mean revenue per market. Return (difference, half of the 95% interval), as shares.

    Each market counts as one sample, because seasons in the same market aren't independent.
    """
    gap = engine - other
    margin = 1.96 * gap.std(ddof=1) / np.sqrt(len(gap)) if len(gap) > 1 else np.nan
    return gap.mean() / other.mean(), margin / other.mean()


def report(results):
    """Print the exam's tables. Return the differences for all markets."""
    players = ["one price", "copy", "hindsight"]
    revenue = {name: np.array([r[name] for r in results]) for name in ["engine", *players]}
    rival = np.array([r["rival"] for r in results])
    two_groups = np.array([r["two_groups"] for r in results])
    count, seasons = revenue["engine"].shape

    rows = [("all markets", np.full(count, True), slice(None))]
    rows += [("one kind of customer", ~two_groups, slice(None))]
    rows += [("two groups", two_groups, slice(None))]
    rows += [(f"rival: {kind}", rival == kind, slice(None)) for kind in RIVALS]
    for first, last in SEASON_BLOCKS:
        if first <= seasons:
            name = f"seasons {first}-{min(last, seasons)}"
            rows += [(name, np.full(count, True), slice(first - 1, last))]

    print("Mean revenue per season. In brackets: the engine's difference with that player and its")
    print("95% interval over markets. The copy bot plays only in markets with a rival.\n")
    print(f"{'':22s}{'markets':>8s}{'engine':>9s}" + "".join(f"{name:>25s}" for name in players))
    overall = {}
    for name, markets, block in rows:
        if not markets.any():
            continue
        line = f"{name:22s}{markets.sum():8d}{revenue['engine'][markets, block].mean():9,.0f}"
        for player in players:
            chosen = markets & (rival != "none") if player == "copy" else markets
            if not chosen.any():
                line += f"{'-':>25s}"
                continue
            mine = revenue["engine"][chosen, block].mean(axis=1)
            other = revenue[player][chosen, block].mean(axis=1)
            gap, margin = difference(mine, other)
            overall.setdefault(player, (gap, margin))  # the first row has all the markets
            line += f"{other.mean():9,.0f} ({gap:+6.1%} ±{margin:5.1%})"
        print(line)

    mean, longest = np.array([r["seconds"] for r in results]).T
    print(f"\ntime per price: {mean.mean() * 1000:.2f} ms on average, {longest.max():.2f} s at most")
    print(f"memory, with the exam itself: {max(r['megabytes'] for r in results):.0f} MB at most")

    def verdict(name, passed):
        print(f"{'PASS' if passed else 'FAIL'}  {name}")

    print()
    if "copy" in overall:
        verdict("earns more than the copy bot in markets with a rival", overall["copy"][0] > 0)
    gap, margin = overall["one price"]
    verdict(
        f"earns at least 5% more than one price (${ONE_PRICE}), with an interval above zero",
        gap >= 0.05 and gap - margin > 0,
    )
    verdict("information only: within 3% of the best price in hindsight", overall["hindsight"][0] >= -0.03)
    return overall


def total_by_price(number, seed, seasons):
    market, rival, *_ = make_market(seed, number)
    return play_fixed_prices(PRICES, market, rival, seasons, [seed, number, 1]).sum(axis=0)


def main():
    parser = argparse.ArgumentParser(description="Play an engine in markets that it has never seen.")
    parser.add_argument("--seed", type=int, default=1, help="1 to 99 are for practice")
    parser.add_argument("--markets", type=int, default=100)
    parser.add_argument("--seasons", type=int, default=100)
    parser.add_argument("--engine", default=ENGINE_FILE, help="Python file that defines p(...)")
    parser.add_argument("--tune", action="store_true", help="find the one price, and don't play the engine")
    args = parser.parse_args()

    start = time.perf_counter()
    numbers = range(args.markets)
    with Pool(PROCESSES) as pool:
        if args.tune:
            totals = sum(pool.imap(partial(total_by_price, seed=args.seed, seasons=args.seasons), numbers))
            best = totals.argmax()
            mean = totals[best] / args.markets / args.seasons
            print(f"best single price over {args.markets} markets: ${PRICES[best]}, ${mean:,.0f} per season")
        else:
            work = partial(examine, engine_file=args.engine, seed=args.seed, seasons=args.seasons)
            print(f"seed {args.seed}, {args.markets} markets, {args.seasons} seasons each\n")
            report(list(pool.imap(work, numbers)))
    print(f"\nfinished in {(time.perf_counter() - start) / 60:.1f} minutes")


if __name__ == "__main__":
    main()
