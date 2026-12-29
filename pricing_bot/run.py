"""Play a pricing function in the market and report its mean revenue per season."""

import argparse
import importlib.util
import sys
from dataclasses import dataclass

import numpy as np

from pricing_bot import log
from pricing_bot.baselines import copy_last_price, fixed_price
from pricing_bot.market import Demand, Market, copy_rival, replay_rival, undercut_rival


@dataclass(frozen=True)
class Result:
    prices: np.ndarray  # your price, shape (seasons, days)
    sales: np.ndarray  # your seats sold, shape (seasons, days)

    @property
    def revenue(self):
        """Revenue of each season."""
        return (self.prices * self.sales).sum(axis=1)

    @property
    def mean(self):
        return self.revenue.mean()

    @property
    def margin(self):
        """Half the width of the 95% interval of the mean. Needs about 30 seasons or more."""
        return 1.96 * self.revenue.std(ddof=1) / np.sqrt(len(self.revenue))


def play(p, market, rival=None, seasons=100, seed=1):
    """Play `p`, a function with the competition's signature, for a number of seasons."""
    rng = np.random.default_rng(seed)
    all_prices = np.zeros((seasons, market.days))
    all_sales = np.zeros((seasons, market.days), dtype=int)

    for season in range(1, seasons + 1):
        stock = rival_stock = market.stock
        rival_price, rival_open = np.nan, False
        seen_prices = np.full((2, market.days), np.nan)  # row 0 is you, row 1 is the rival
        sales = all_sales[season - 1]
        info = None

        # The extra day after the last one shows `p` the last day's sales, as the competition does.
        for day in range(1, market.days + 2):
            past = day - 1
            if rival is not None and day <= market.days:
                last_price = seen_prices[0, past - 1] if past else None
                rival_price, rival_open = rival(season, day, last_price, rival_stock)

            price, info = p(
                season,
                day,
                seen_prices[:, :past].copy() if past else None,
                sales[:past].copy() if past else None,
                rival_open,
                info,
            )
            if day > market.days:
                break
            price = round(float(price), 2)
            if not (np.isfinite(price) and price >= 0):
                raise ValueError(f"season {season}, day {day}: {price} is not a valid price")

            wanted, rival_wanted = market.sell_one_day(
                rng,
                day,
                price if stock > 0 else np.inf,
                rival_price if rival_open else np.inf,
            )
            sales[past] = min(wanted[0], stock)
            stock -= sales[past]
            rival_stock -= min(rival_wanted[0], rival_stock)
            seen_prices[:, past] = price, rival_price

        all_prices[season - 1] = seen_prices[0]
    return Result(all_prices, all_sales)


def load_engine(path):
    """Load the function `p` from a Python file."""
    spec = importlib.util.spec_from_file_location("pricing_engine", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # some Python features, such as dataclasses, look here
    spec.loader.exec_module(module)
    return module.p


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", help="Python file that defines p(...)")
    parser.add_argument("--rival", choices=["none", "undercut", "copy", "replay"], default="none")
    parser.add_argument("--price", type=float, default=65.0, help="price of the fixed baseline")
    parser.add_argument("--seasons", type=int, default=100)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--stock", type=int, default=80, help="seats for you and for the rival")
    parser.add_argument("--days", type=int, default=100)
    parser.add_argument("--log", help=f"competition CSV for --rival replay (or set {log.LOG_VARIABLE})")
    parser.add_argument("--competition", help="competition ID for --rival replay")
    args = parser.parse_args()

    if args.rival == "replay":
        if args.days != 100 or args.seasons > 100:
            parser.error("--rival replay needs --days 100 and at most 100 seasons")
        matches = log.load(args.log)
        training, _ = log.split(matches.ids)
        competition = args.competition or training[0]
        if competition not in training:
            parser.error(f"{competition} isn't one of the 39 training competitions")
        match = matches.pick([competition])
        rival = replay_rival(match.rival_prices[0], match.rival_open[0])
    else:
        rival = {"none": None, "undercut": undercut_rival(), "copy": copy_rival()}[args.rival]

    players = {f"Fixed price {args.price:g}": fixed_price(args.price)}
    if rival is not None:
        players["Copy the rival's last price"] = copy_last_price()
    if args.engine:
        players[args.engine] = load_engine(args.engine)

    market = Market(Demand.load(), args.stock, args.days)
    print(f"rival: {args.rival}, {args.seasons} seasons, seed {args.seed}")
    for name, p in players.items():
        result = play(p, market, rival, args.seasons, args.seed)
        sold = result.sales.sum(axis=1).mean()
        print(f"{name:30s} ${result.mean:7,.0f} ± {result.margin:3.0f} per season, {sold:.1f} seats sold")


if __name__ == "__main__":
    main()
