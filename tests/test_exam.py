import numpy as np
import pytest

from pricing_bot import exam
from pricing_bot.baselines import copy_last_price, fixed_price
from pricing_bot.market import Demand, Market, fixed_rival, undercut_rival
from pricing_bot.run import play

MARKETS = [exam.make_market(5, number) for number in range(300)]


def write_engine(folder, body):
    file = folder / "engine.py"
    file.write_text(f"def p(season, day, prices, demand, rival_has_stock, info=None):\n    {body}\n")
    return file


def test_markets_stay_in_the_frozen_ranges():
    for market, rival, kind, two_groups in MARKETS:
        demand = market.demand
        assert (market.stock, market.days) == (80, 100)
        assert 35 <= demand.value_mean <= 85
        assert 0.20 <= demand.value_sd / demand.value_mean <= 0.35
        assert 200 <= demand.arrivals(np.arange(1, 101), 100).sum() <= 500
        assert 1 <= demand.arrivals_end / demand.arrivals_start <= 2
        assert isinstance(demand, exam.TwoGroups) == two_groups
        if kind == "fixed price":
            assert 0.69 < rival(1, 50, 20, 80)[0] / demand.value_mean < 1.21
    assert sum(two_groups for *_, two_groups in MARKETS) == 150
    for kind in exam.RIVALS:  # equal chance: 60 of 300 expected
        assert 35 < sum(k == kind for _, _, k, _ in MARKETS) < 85


def test_same_seed_makes_the_same_markets():
    assert exam.make_market(5, 3)[0] == MARKETS[3][0]
    assert exam.make_market(6, 3)[0] != MARKETS[3][0]


def test_rivals_follow_their_rule():
    expected = {"$1 below": 49, "10% below": 45, "copies": 50}
    for _, rival, kind, _ in MARKETS[:40]:
        if kind in expected:
            assert rival(1, 2, 50.0, 80) == (expected[kind], True)
            assert rival(1, 1, None, 80) == (65, True)  # the start says nothing about the market
            assert not rival(1, 2, 50.0, 0)[1]


def test_two_groups_come_at_different_times_and_pay_differently():
    demand = exam.TwoGroups(3, 3, 60, 12, gap=0.3, business_start=0.2, business_end=0.8)
    rng = np.random.default_rng(1)
    first, last = (demand.draw_values(rng, day, 100, 100_000) for day in (1, 100))
    assert first.mean() == pytest.approx(0.8 * 42 + 0.2 * 78, rel=0.01)
    assert last.mean() == pytest.approx(0.2 * 42 + 0.8 * 78, rel=0.01)
    # Both values of a customer come from the same group, but are otherwise independent.
    one_group = exam.TwoGroups(3, 3, 60, 12, gap=0.3, business_start=1, business_end=1)
    values = one_group.draw_values(rng, 1, 100, 100_000)
    assert values.std() == pytest.approx(12 * 1.3, rel=0.02)
    assert abs(np.corrcoef(values.T)[0, 1]) < 0.02


@pytest.mark.parametrize("number", range(10))
def test_fast_fixed_prices_equal_the_normal_runner(number):
    market, rival, *_ = MARKETS[number]
    prices = np.array([20, 45, 60, 90])
    fast = exam.play_fixed_prices(prices, market, rival, seasons=3, seed=4)
    for i, price in enumerate(prices):
        slow = play(fixed_price(price), market, rival, seasons=3, seed=4).revenue
        assert fast[:, i] == pytest.approx(slow)


def test_examine_compares_the_players_on_the_same_customers(tmp_path):
    number = next(i for i, market in enumerate(MARKETS) if market[2] == "10% below")
    engine = write_engine(tmp_path, f"return {exam.ONE_PRICE}, info")
    result = exam.examine(number, engine, seed=5, seasons=4)
    assert result["engine"] == pytest.approx(result["one price"])
    market, rival, *_ = MARKETS[number]
    assert result["copy"] == pytest.approx(play(copy_last_price(), market, rival, 4, [5, number, 1]).revenue)
    assert result["hindsight"].mean() >= result["one price"].mean()

    alone = next(i for i, market in enumerate(MARKETS) if market[2] == "none")
    assert np.isnan(exam.examine(alone, engine, seed=5, seasons=2)["copy"]).all()


def test_the_engine_is_loaded_again_for_each_market(tmp_path):
    file = tmp_path / "engine.py"
    file.write_text(
        "calls = []\n"
        "def p(season, day, prices, demand, rival_has_stock, info=None):\n"
        "    calls.append(1)\n"
        "    return (60 if len(calls) <= 101 else 0), info\n"
    )
    for _ in range(2):  # an engine that remembers the first market would earn nothing here
        assert exam.examine(0, file, seed=5, seasons=1)["engine"].sum() > 0


def test_difference_uses_markets_as_samples():
    gap, margin = exam.difference(np.array([110.0, 130.0]), np.array([100.0, 100.0]))
    assert gap == pytest.approx(0.20)
    assert margin == pytest.approx(1.96 * np.std([10, 30], ddof=1) / np.sqrt(2) / 100)


def fake_results(engine, one_price):
    base = {"two_groups": False, "seconds": (0.001, 0.002), "megabytes": 50.0}
    return [
        {
            **base,
            "rival": kind,
            "engine": np.full(30, engine + i),
            "one price": np.full(30, one_price + 0.5 * i),
            "copy": np.full(30, np.nan if kind == "none" else 80.0),
            "hindsight": np.full(30, 112.0),
        }
        for i, kind in enumerate(["none", "copies", "none", "copies"])
    ]


def test_report_and_verdicts(capsys):
    overall = exam.report(fake_results(engine=110, one_price=100))
    text = capsys.readouterr().out
    assert overall["copy"][0] == pytest.approx(112 / 80 - 1)  # only the markets with a rival
    assert text.count("PASS") == 3 and "FAIL" not in text
    assert "seasons 21-30" in text and "rival: none" in text

    exam.report(fake_results(engine=104, one_price=100))
    text = capsys.readouterr().out
    assert "FAIL  earns at least 5% more than one price" in text
    assert "FAIL  information only" in text


def test_fixed_rival_and_percent_rival():
    assert fixed_rival(42)(1, 9, 80.0, 1) == (42, True)
    assert undercut_rival(by=0, percent=10)(1, 9, 33.33, 1) == (30.0, True)
    assert undercut_rival(by=1, floor=5)(1, 9, 3.0, 1)[0] == 5
    assert Market(Demand.load()).stock == 80
