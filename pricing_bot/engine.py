"""A pricing engine that learns a market it has never seen.

1. Remember: the prices it set, and what sold.
2. Guess: how many seats would sell at each price on each day. The guess is four numbers, and the
   engine also keeps track of how unsure it is about them.
3. Choose: the price that would earn the most from today on, given the seats and days left.

What it assumes: 80 seats, 100 days, and seasons that are mostly alike. Fewer customers buy when
your price rises, or when the rival is cheaper. The rival keeps its last seen distance from you.
"""

import numpy as np

SEATS, DAYS = 80, 100
PRICES = np.arange(1.0, 151.0)  # the prices to choose from, in dollars
RECENT = 20  # seasons to learn from, so that old ones are forgotten if the market changes

# The four numbers of the guess, before any sale is seen, and how far off each one could be. They are
# deliberately rough. The competition says that prices above $100 sell almost nothing, so start at $50.
START = np.array(
    [
        np.log(2 * SEATS / DAYS),  # customers per day, as a logarithm so that it stays positive
        50.0,  # typical value of a seat to a customer, halfway through the season
        0.0,  # change of that value from the first day to the last
        np.log(10.0),  # how much customers differ, also as a logarithm
    ]
)
DOUBT = np.array([1.0, 25.0, 20.0, 0.5])


class Memory:
    """1. Remember."""

    def __init__(self):
        self.days = []  # one row per day: (time in season, own price, rival price, seats sold)
        self.gap = 0.0  # the rival's price minus your price of the day before, when last seen
        self.open_days = []  # per season: on how many days the rival had seats
        self.rival_open = False
        self.random = np.random.default_rng(0)  # a fixed seed, so that a run can be repeated
        self.guess = START
        self.doubt = np.diag(DOUBT)

    def add_yesterday(self, day, prices, demand):
        # With only a few seats left, sales are cut off by the stock and say less about demand.
        # With none left, the price isn't a real one either.
        if SEATS - demand[:-1].sum() <= 5:
            return
        rival_price = np.inf  # a rival without seats is like a rival that is far too expensive
        if self.rival_open and np.isfinite(prices[1, -1]):
            rival_price = prices[1, -1]
            if day > 2:
                self.gap = rival_price - prices[0, -2]
        self.days.append((time_in_season(day - 1), prices[0, -1], rival_price, demand[-1]))


def time_in_season(day):
    return day / DAYS - 0.5  # from -0.5 to 0.5


def expected_sales(guess, time, price, rival_price):
    """2. Guess: average seats sold in a day.

    Each customer chooses between you, the rival, and not buying. Your share is
    1 / (1 + pull of not buying + pull of the rival). Both pulls grow with your price.
    """
    customers, value, drift, spread = np.exp(guess[0]), guess[1], guess[2], np.exp(guess[3])
    not_buying = np.exp(np.minimum((price - value - drift * time) / spread, 50))
    rival = np.exp(np.minimum((price - rival_price) / spread, 50))
    return customers / (1 + not_buying + rival) + 1e-9


def learn(memory):
    """Move the guess to the four numbers that best explain the sales of recent seasons.

    This is a Poisson regression, solved with Fisher scoring. The start guess counts as weak
    evidence, so that a few days of sales can't push the numbers to extremes.
    """
    if not memory.days:
        return
    time, price, rival_price, sold = np.array(memory.days[-RECENT * DAYS :]).T
    guess = memory.guess
    for _ in range(25):
        now = expected_sales(guess, time, price, rival_price)
        nudges = np.diag(DOUBT * 1e-4)
        slopes = [(expected_sales(guess + n, time, price, rival_price) - now) / n.sum() for n in nudges]
        slopes = np.array(slopes)  # how expected sales react to each number
        evidence = (slopes / now) @ slopes.T + np.diag(1 / DOUBT**2)
        pull = slopes @ (sold / now - 1) - (guess - START) / DOUBT**2
        step = np.linalg.solve(evidence, pull)
        size = np.abs(step / DOUBT).max()
        guess = guess + step / max(1, 2 * size)  # short steps, so that it can't overshoot
        if size < 1e-3:
            break
    memory.guess = guess
    memory.doubt = np.linalg.cholesky(np.linalg.inv(evidence))  # more evidence, less doubt


def predict(memory):
    """Fill two tables with expected sales for each day and price: with and without the rival.

    After the first season, the tables use a random guess near the best one. When the engine is
    unsure, "near" is wide, so it tries prices that it wouldn't try otherwise. That is how it
    keeps learning. When it's sure, the random guess is almost the best guess.
    """
    guess = memory.guess + memory.doubt @ memory.mood
    time = time_in_season(np.arange(1, DAYS + 1))[:, None]
    memory.with_rival = expected_sales(guess, time, PRICES, PRICES + memory.gap)
    memory.alone = expected_sales(guess, time, PRICES, np.inf)


def choose(memory, day, seats_left):
    """3. Choose: the single price that would earn the most from today to the last day."""
    last_rival_day = day - 1  # the rival has no seats today, and it won't get new ones
    if memory.rival_open:
        past = memory.open_days[:-1]
        usual = round(np.mean(past)) if past else DAYS
        last_rival_day = max(usual, day)
    wanted = memory.with_rival[day - 1 : last_rival_day].sum(axis=0)
    wanted = wanted + memory.alone[last_rival_day:].sum(axis=0)
    revenue = PRICES * np.minimum(wanted, seats_left)
    return float(PRICES[revenue.argmax()])


_memory = None  # used when the competition doesn't hand the memory back on day 1


def p(
    current_selling_season,
    selling_period_in_current_season,
    prices_historical_in_current_season,
    demand_historical_in_current_season,
    competitor_has_capacity_current_period_in_current_season,
    information_dump=None,
):
    global _memory
    season, day = current_selling_season, selling_period_in_current_season
    prices, demand = prices_historical_in_current_season, demand_historical_in_current_season

    memory = _memory if information_dump is None else information_dump
    if memory is None or (season == 1 and day == 1):
        memory = Memory()  # a new competition
    _memory = memory

    seats_left = SEATS
    if day == 1:
        memory.open_days.append(0)
        # One random guess per season. The first season uses the best guess, because "near" is so
        # wide then that a random guess can waste the whole season.
        memory.mood = memory.random.standard_normal(len(START)) * (season > 1)
    else:
        memory.add_yesterday(day, prices, demand)
        seats_left -= int(demand.sum())
    if day > DAYS:  # the season is over, and this call only shows the last sales
        return float(PRICES[-1]), memory

    memory.rival_open = bool(competitor_has_capacity_current_period_in_current_season)
    memory.open_days[-1] += memory.rival_open
    if day == 1 or season == 1:  # the first season teaches the most, so rethink every day
        learn(memory)
        predict(memory)
    if seats_left <= 0:
        return float(PRICES[-1]), memory
    return choose(memory, day, seats_left), memory
