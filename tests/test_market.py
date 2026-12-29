import time

import numpy as np
import pytest

from pricing_bot.baselines import copy_last_price, fixed_price
from pricing_bot.market import Demand, Market, copy_rival, replay_rival, undercut_rival
from pricing_bot.run import load_engine, play

DEMAND = Demand.load()
MARKET = Market(DEMAND)
RIVALS = {"none": None, "undercut": undercut_rival(), "copy": copy_rival()}


def test_same_seed_gives_the_same_result():
    first, second, other = (
        play(copy_last_price(), MARKET, undercut_rival(), 5, seed) for seed in (7, 7, 8)
    )
    assert np.array_equal(first.sales, second.sales)
    assert np.array_equal(first.prices, second.prices)
    assert not np.array_equal(first.sales, other.sales)


@pytest.mark.parametrize("rival", RIVALS.values(), ids=RIVALS)
@pytest.mark.parametrize("price", [0, 1, 40, 65])
def test_sales_never_exceed_the_stock(price, rival):
    sales = play(fixed_price(price), MARKET, rival, 10).sales
    assert sales.min() >= 0
    assert sales.sum(axis=1).max() <= MARKET.stock


def test_a_higher_price_never_raises_expected_sales():
    prices = np.arange(0, 100.1, 0.5)  # the log covers 0.1 to 100
    rival_prices = np.array([0.1, 20, 40, 50, 60, 70, 80, 100, 999, np.inf])
    for day in (1, 50, 100):
        sales = DEMAND.expected_sales(day, 100, prices[:, None], rival_prices)
        assert np.diff(sales, axis=0).max() <= 1e-9  # more expensive: never more sales
        assert np.diff(sales, axis=1).min() >= -1e-9  # rival more expensive: never fewer sales


def test_demand_rises_and_prices_above_100_sell_almost_nothing():
    sales = DEMAND.expected_sales(np.arange(1, 101), 100, 60)
    assert np.diff(sales).min() >= 0
    assert DEMAND.expected_sales(np.arange(1, 101), 100, 100.01).sum() < 2  # of 80 seats


@pytest.mark.parametrize("price, rival_price", [(60, np.inf), (60, 60), (75, 55), (30, 80)])
def test_drawn_customers_match_the_formula(price, rival_price):
    rng = np.random.default_rng(3)
    days = 20_000
    mine, rivals = np.mean(
        [MARKET.sell_one_day(rng, 50, price, rival_price) for _ in range(days)], axis=0
    )
    for sold, expected in [
        (mine, DEMAND.expected_sales(50, 100, price, rival_price)),
        (rivals, DEMAND.expected_sales(50, 100, rival_price, price)),
    ]:
        assert abs(sold - expected) < 4 * np.sqrt(expected / days) + 1e-9


def test_other_market_sizes():
    hotel = Market(Demand(4, 8, 90, 25), stock=20, days=10)
    result = play(fixed_price(80), hotel, seasons=50)
    assert result.sales.shape == (50, 10)
    assert 10 < result.sales.sum(axis=1).mean() <= 20


def test_engine_sees_what_the_competition_shows():
    calls = []

    def engine(season, day, prices, demand, rival_has_stock, info=None):
        calls.append((season, day, prices, demand, rival_has_stock, info))
        return 50 + day, day

    small = Market(DEMAND, stock=80, days=4)
    result = play(engine, small, undercut_rival(by=2, start=60), seasons=2)

    # One extra call after the last day shows the last day's sales.
    assert [(season, day) for season, day, *_ in calls] == [(s, d) for s in (1, 2) for d in range(1, 6)]
    for season, day, prices, demand, rival_has_stock, info in calls:
        if day == 1:
            assert prices is None and demand is None and info is None
            continue
        assert prices.shape == (2, day - 1) and demand.shape == (day - 1,)
        assert prices[0].tolist() == [50 + d for d in range(1, day)]
        assert prices[1].tolist() == ([60] + [48 + d for d in range(1, day)])[: day - 1]
        assert demand.tolist() == result.sales[season - 1, : day - 1].tolist()
        assert info == day - 1


def test_rival_closes_when_it_sells_out():
    seen = []

    def engine(season, day, prices, demand, rival_has_stock, info=None):
        seen.append(rival_has_stock)
        return 100, info

    def cheap(season, day, your_last_price, stock_left):
        return 1, stock_left > 0

    play(engine, MARKET, cheap, seasons=1)
    assert seen[0] and not seen[-1]
    assert seen == sorted(seen, reverse=True)  # once closed, it stays closed

    seen.clear()
    play(engine, MARKET, replay_rival(np.full((1, 100), 999.0), np.ones((1, 100), bool)), 1)
    assert all(seen)  # also on the extra call after the last day


def test_replayed_rival_and_its_effect():
    prices = np.full((3, 100), 40.0)
    prices[:, 1] = 41.5
    open_all, open_never = np.ones((3, 100), bool), np.zeros((3, 100), bool)
    seen = play(copy_last_price(start=12), MARKET, replay_rival(prices, open_all), 3).prices
    assert seen[0, :4].tolist() == [12, 40, 41.5, 40]

    engine = fixed_price(70)
    against_open = play(engine, MARKET, replay_rival(prices, open_all), 3)
    against_closed = play(engine, MARKET, replay_rival(prices, open_never), 3)
    alone = play(engine, MARKET, None, 3)
    assert against_open.sales.sum() < against_closed.sales.sum()
    assert np.array_equal(against_closed.sales, alone.sales)


@pytest.mark.parametrize("price", [float("nan"), float("inf"), -1])
def test_an_invalid_price_stops_the_run(price):
    with pytest.raises(ValueError, match="not a valid price"):
        play(fixed_price(price), MARKET, seasons=1)


def test_engine_file(tmp_path):
    file = tmp_path / "engine.py"
    file.write_text(
        "from __future__ import annotations\n"
        "from dataclasses import dataclass\n"
        "@dataclass\n"
        "class State:\n"
        "    price: float = 64.999\n"
        "def p(season, day, prices, demand, rival_has_stock, info=None):\n"
        "    return State().price, info\n"
    )
    result = play(load_engine(file), MARKET, seasons=2)
    assert (result.prices == 65).all()  # prices are rounded to cents


def test_interval_covers_the_long_run_mean():
    small = Market(DEMAND, stock=8, days=10)
    engine = fixed_price(75)  # doesn't always sell out, so revenue varies
    truth = play(engine, small, seasons=2000, seed=0).mean
    runs = [play(engine, small, seasons=50, seed=seed) for seed in range(1, 41)]
    covered = sum(abs(run.mean - truth) <= run.margin for run in runs)
    assert covered >= 34  # 38 of 40 expected


def test_100_seasons_run_in_less_than_five_seconds():
    start = time.perf_counter()
    play(fixed_price(65), MARKET, undercut_rival(), seasons=100)
    assert time.perf_counter() - start < 5
