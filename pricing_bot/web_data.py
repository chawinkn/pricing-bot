"""Play the engine in 60 markets and save everything that the web game needs in web/data.json.

The page doesn't contain the engine. It replays the prices saved here, against the same customers
that the player meets.
"""

import json
from dataclasses import replace
from pathlib import Path

import numpy as np

from pricing_bot.engine import PRICES
from pricing_bot.exam import ENGINE_FILE, make_market, play_fixed_prices
from pricing_bot.run import load_engine, play

DATA_FILE = Path(__file__).parent.parent / "web" / "data.json"
SEED = 10  # chosen before any result was seen, and not used in any earlier exam
MARKETS = 60
SEASONS = 3
LOWEST, HIGHEST = int(PRICES[0]), int(PRICES[-1])  # the player gets the engine's price range


class Recorder:
    """A market's demand that also writes down each customer's value."""

    def __init__(self, demand):
        self.demand = demand
        self.values = []  # one array per day

    def arrivals(self, *args):
        return self.demand.arrivals(*args)

    def draw_values(self, *args):
        values = self.demand.draw_values(*args)
        self.values.append(values[:, 0])
        return values


def highest_price(values):
    """Turn customers' values into the highest whole-dollar price that each one pays.

    A customer buys if the value is above the price. The page only uses whole dollars, so this
    small number gives exactly the same answer as the value. A 0 means that they never buy.
    """
    limits = np.clip(np.ceil(values) - 1, 0, HIGHEST)
    return sorted(limits.astype(int).tolist(), reverse=True)


def best_price(revenue):
    """Return the single price with the highest revenue, chosen after the fact."""
    return {"price": LOWEST + int(revenue.argmax()), "money": int(round(revenue.max()))}


def play_market(number, seed=SEED):
    market = make_market(seed, number)[0]  # without its rival
    customers = [seed, number, 1]
    recorder = Recorder(market.demand)
    engine = play(
        load_engine(ENGINE_FILE), replace(market, demand=recorder), None, SEASONS, customers
    )
    if (engine.prices != engine.prices.round()).any():
        raise ValueError("the page only knows whole-dollar prices")
    fixed = play_fixed_prices(np.arange(LOWEST, HIGHEST + 1), market, None, SEASONS, customers)
    seasons = [
        {
            "customers": [
                highest_price(values)
                for values in recorder.values[season * market.days : (season + 1) * market.days]
            ],
            "engine": {
                "prices": engine.prices[season].astype(int).tolist(),
                "sales": engine.sales[season].tolist(),
                "money": int(engine.revenue[season]),
            },
            "best": best_price(fixed[season]),
        }
        for season in range(SEASONS)
    ]
    return {"seasons": seasons, "best": best_price(fixed.sum(axis=0))}


def make_data():
    market = make_market(SEED, 0)[0]
    return {
        "seed": SEED,
        "seats": market.stock,
        "days": market.days,
        "lowestPrice": LOWEST,
        "highestPrice": HIGHEST,
        "markets": [play_market(number) for number in range(MARKETS)],
    }


def main():
    DATA_FILE.parent.mkdir(exist_ok=True)
    DATA_FILE.write_text(json.dumps(make_data(), separators=(",", ":")) + "\n")
    print(f"saved {MARKETS} markets with {SEASONS} seasons each in {DATA_FILE.name}")


if __name__ == "__main__":
    main()
