"""Tests of the log, the fit and the replay. They use made-up logs, so they run without the CSV."""

import numpy as np
import pytest

from pricing_bot import log
from pricing_bot.baselines import fixed_price
from pricing_bot.check import one_day_ahead, replay
from pricing_bot.fit import fit_matches
from pricing_bot.market import Demand, Market, replay_rival
from pricing_bot.run import play

DEMAND = Demand.load()


def logged(engine, demand, rival_prices, rival_open, seed=5):
    """Play an engine in the market and return the result as if it were a competition log."""
    rival = replay_rival(rival_prices, rival_open)
    result = play(engine, Market(demand), rival, log.SEASONS, seed)
    return log.Matches(
        ids=np.array(["AAA"]),
        opponents=np.array(["MadeUp"]),
        prices=result.prices[None],
        rival_prices=rival_prices[None],
        sales=result.sales[None].astype(float),
        rival_open=rival_open[None],
    )


def random_rival(seed=0):
    rng = np.random.default_rng(seed)
    prices = rng.uniform(40, 90, (log.SEASONS, log.DAYS)).round(1)
    is_open = np.arange(log.DAYS) < rng.integers(50, 101, (log.SEASONS, 1))
    return prices, is_open


def test_split_holds_out_every_fourth_id():
    ids = [f"id{i:02d}" for i in range(52)]
    training, held_out = log.split(reversed(ids))
    assert held_out == ids[3::4] and len(held_out) == 13
    assert sorted(training + held_out) == ids


def test_load_reads_the_csv(tmp_path, monkeypatch):
    header = "competition_id,selling_season,selling_period,competitor_id,price_competitor,price,demand,competitor_has_capacity,calculation_duration,errors"
    lines = [
        f"{match},{season},{day},Rival{match},{day}.5,{season}.0,{day % 2},{day <= 60},0.01,"
        for match in "BA"
        for season in range(1, 101)
        for day in range(100, 0, -1)  # the order of the rows doesn't matter
    ]
    file = tmp_path / "log.csv"
    file.write_text("\n".join([header, *lines]))
    monkeypatch.setenv(log.LOG_VARIABLE, str(file))
    matches = log.load()
    assert matches.ids.tolist() == ["A", "B"]
    assert matches.opponents.tolist() == ["RivalA", "RivalB"]
    assert matches.prices[0, 6, 0] == 7 and matches.rival_prices[1, 0, 9] == 10.5
    assert matches.sales[0, 0, :3].tolist() == [1, 0, 1]
    assert matches.rival_open[0, 0, 59] and not matches.rival_open[0, 0, 60]
    assert matches.stock_left[0, 0, :4].tolist() == [80, 79, 79, 78]
    assert matches.pick(["B"]).opponents.tolist() == ["RivalB"]

    file.write_text("\n".join([header, *lines[1:]]))
    with pytest.raises(ValueError, match="missing"):
        log.load(file)


def test_fit_finds_the_numbers_that_made_the_log():
    truth = Demand(2.0, 5.0, 55.0, 12.0)
    own_prices = np.random.default_rng(1).uniform(45, 90, (log.SEASONS, log.DAYS))

    def engine(season, day, *_):
        return own_prices[season - 1, min(day, log.DAYS) - 1], None

    found = fit_matches(logged(engine, truth, *random_rival()))
    assert found.arrivals_start == pytest.approx(truth.arrivals_start, rel=0.15)
    assert found.arrivals_end == pytest.approx(truth.arrivals_end, rel=0.15)
    assert found.value_mean == pytest.approx(truth.value_mean, rel=0.05)
    assert found.value_sd == pytest.approx(truth.value_sd, rel=0.1)


def test_replay_is_exact_when_prices_do_not_follow_sales():
    matches = logged(fixed_price(70), DEMAND, *random_rival())
    real = (matches.prices * matches.sales).sum(axis=2).mean()
    again = (matches.prices * replay(matches, Market(DEMAND), 3)).sum(axis=2).mean()
    assert again == pytest.approx(real, rel=0.02)


def test_replay_runs_low_when_prices_follow_sales():
    """The main check has a built-in error, even if the demand numbers are exactly right.

    This seller raises its price when it is ahead of an even schedule, as the logged player does.
    Its log is replayed in the same market that made it. The replay has other customers, so the
    prices no longer fit the stock: seats run out too early or are left over.
    """

    def tracks_stock(season, day, prices, demand, rival_has_stock, info=None):
        sold = 0 if demand is None else demand.sum()
        if sold >= 80:
            return 0.1, info  # the logged player does this too
        return 30 if day >= 99 else np.clip(66 + 1.5 * (sold - 0.8 * (day - 1)), 20, 100), info

    matches = logged(tracks_stock, DEMAND, *random_rival())
    real = (matches.prices * matches.sales).sum(axis=2).mean()
    again = (matches.prices * replay(matches, Market(DEMAND), 3)).sum(axis=2).mean()
    ahead = (matches.prices * one_day_ahead(matches, DEMAND)).sum(axis=2).mean()
    assert -0.09 < again / real - 1 < -0.03
    assert ahead == pytest.approx(real, rel=0.02)
