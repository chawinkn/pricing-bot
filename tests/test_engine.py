import ast
import pickle
import time

import numpy as np
import pytest

from pricing_bot import engine, exam
from pricing_bot.market import Demand, Market, fixed_rival, undercut_rival
from pricing_bot.run import load_engine, play

MARKET = Market(Demand(3, 5, 70, 18))


def fresh_engine():
    return load_engine(exam.ENGINE_FILE)


def test_engine_only_uses_numpy_and_writes_no_files(tmp_path, monkeypatch):
    tree = ast.parse(exam.ENGINE_FILE.read_text())
    imports = [node for node in ast.walk(tree) if isinstance(node, ast.Import | ast.ImportFrom)]
    assert [ast.unparse(node) for node in imports] == ["import numpy as np"]
    monkeypatch.chdir(tmp_path)
    play(fresh_engine(), MARKET, seasons=2)
    assert list(tmp_path.iterdir()) == []


def test_both_ways_of_passing_the_memory_give_the_same_prices():
    only_within_a_season = play(fresh_engine(), MARKET, undercut_rival(), 4).prices

    p = fresh_engine()
    kept = {"info": None}

    def always(season, day, prices, demand, rival_has_stock, info):
        price, kept["info"] = p(season, day, prices, demand, rival_has_stock, kept["info"])
        return price, None

    assert np.array_equal(play(always, MARKET, undercut_rival(), 4).prices, only_within_a_season)


def test_memory_can_be_saved_and_loaded_between_days():
    normal = play(fresh_engine(), MARKET, undercut_rival(), 2).prices
    kept = {"info": pickle.dumps(None)}

    def saves(season, day, prices, demand, rival_has_stock, info):
        price, info = engine.p(season, day, prices, demand, rival_has_stock, pickle.loads(kept["info"]))
        kept["info"] = pickle.dumps(info)
        return price, None

    assert np.array_equal(play(saves, MARKET, undercut_rival(), 2).prices, normal)


@pytest.mark.parametrize("hand_back", [False, True])
def test_a_new_competition_starts_fresh(hand_back):
    p = fresh_engine()
    first = play(p, MARKET, undercut_rival(), 3).prices
    old = {"info": p(4, 1, None, None, True, None)[1]}  # the memory of the first competition

    def with_old_memory(season, day, prices, demand, rival_has_stock, info):
        if hand_back and season == 1 and day == 1:
            info = old["info"]
        return p(season, day, prices, demand, rival_has_stock, info)

    assert np.array_equal(play(with_old_memory, MARKET, undercut_rival(), 3).prices, first)


def test_works_without_the_extra_call_after_the_last_day():
    p = fresh_engine()

    def no_extra_call(season, day, *rest):
        return p(season, day, *rest) if day <= 100 else (1, None)

    revenue = play(no_extra_call, MARKET, undercut_rival(), 5).mean
    assert revenue > play(lambda *_: (45.0, None), MARKET, undercut_rival(), 5).mean


@pytest.mark.parametrize("demand", [Demand(0, 0, 50, 10), Demand(90, 90, 300, 10), Demand(3, 3, 5, 1)])
@pytest.mark.parametrize("rival", [None, undercut_rival(), fixed_rival(999.0), fixed_rival(0.0)])
def test_prices_are_always_valid_in_extreme_markets(demand, rival):
    with np.errstate(all="raise", under="ignore"):
        prices = play(fresh_engine(), Market(demand), rival, 3).prices
    assert np.isin(prices, engine.PRICES).all()
    assert prices.min() > 0


def test_expected_sales_react_the_right_way():
    prices = np.arange(1.0, 151.0)
    for time_in_season in (-0.5, 0, 0.5):
        for rival_price in (1, 50, 100, np.inf):
            sales = engine.expected_sales(engine.START, time_in_season, prices, rival_price)
            assert np.diff(sales).max() <= 0
        sales = engine.expected_sales(engine.START, time_in_season, 50, np.array([1, 50, 100, np.inf]))
        assert np.diff(sales).min() > 0


def test_learns_what_sells_and_gets_less_unsure():
    p = fresh_engine()
    play(p, MARKET, None, 15)
    memory = p(16, 1, None, None, False, None)[1]
    for day in (10, 90):
        for price in (80, 85, 90):  # it mostly sets these prices, so it only learns about these
            guess = engine.expected_sales(memory.guess, engine.time_in_season(day), price, np.inf)
            truth = MARKET.demand.expected_sales(day, 100, price)
            assert guess == pytest.approx(truth, rel=0.1)
    assert (np.sqrt(np.diag(memory.doubt @ memory.doubt.T)) < engine.DOUBT / 2).all()


def test_the_price_after_selling_out_does_not_count_as_a_gap():
    memory = engine.Memory()
    memory.rival_open = True
    prices = np.array([[60.0, 60.0, 150.0, 150.0], [67.0, 67.0, 67.0, 67.0]])
    memory.add_yesterday(3, prices[:, :2], np.array([1, 79]))
    assert memory.gap == 7
    memory.add_yesterday(5, prices, np.array([1, 79, 0, 0]))  # sold out on day 2
    assert memory.gap == 7


def test_a_missing_rival_price_does_not_ruin_later_seasons():
    def broken_rival(season, day, your_last_price, stock_left):
        return (np.nan if (season, day) == (1, 10) else 60.0), stock_left > 0

    broken = play(fresh_engine(), MARKET, broken_rival, 4).revenue
    normal = play(fresh_engine(), MARKET, fixed_rival(60.0), 4).revenue
    assert broken[1:].mean() > 0.9 * normal[1:].mean()


def test_the_first_season_does_not_depend_on_random_numbers(monkeypatch):
    first = play(fresh_engine(), MARKET, undercut_rival(), 2).prices
    generator = np.random.default_rng
    monkeypatch.setattr(np.random, "default_rng", lambda seed=None: generator(3 if seed == 0 else seed))
    other = play(fresh_engine(), MARKET, undercut_rival(), 2).prices
    assert np.array_equal(first[0], other[0])
    assert not np.array_equal(first[1], other[1])  # from the second season on, it explores


def test_forgets_old_seasons():
    def sales(price, days):
        return [(0.0, price, np.inf, sold) for sold in days]

    recent = sales(40.0, [2, 3, 1, 2] * (engine.RECENT * engine.DAYS // 4))
    only_recent, with_old = engine.Memory(), engine.Memory()
    only_recent.days = recent
    with_old.days = sales(90.0, [4] * 500) + recent
    engine.learn(only_recent)
    engine.learn(with_old)
    assert np.array_equal(only_recent.guess, with_old.guess)


def memory_with(sales_alone, sales_with_rival=0.0, past_open_days=(), rival_open=False):
    memory = engine.Memory()
    memory.alone = np.tile(sales_alone, (engine.DAYS, 1))
    memory.with_rival = np.full_like(memory.alone, sales_with_rival)
    memory.open_days = [*past_open_days, 1]
    memory.rival_open = rival_open
    return memory


def test_fewer_seats_or_more_days_mean_a_higher_price():
    line = np.maximum(2 - engine.PRICES / 50, 0)  # sales per day: 1 at $50, 0 at $100
    memory = memory_with(line)
    # 10 days left: 5 seats sell out at $75. With 80 seats, $50 earns the most: 10 x $50.
    assert engine.choose(memory, 91, 5) == 75
    assert engine.choose(memory, 91, 80) == 50
    # 50 days left and the same 5 seats: 0.1 a day is enough, which is $95.
    assert engine.choose(memory, 51, 5) == 95


def test_counts_on_the_rival_only_until_its_usual_last_day():
    line = np.maximum(2 - engine.PRICES / 50, 0)
    never_sold_out = memory_with(line, line / 2, [100, 100], rival_open=True)
    sold_out_early = memory_with(line, line / 2, [50, 52], rival_open=True)
    alone = memory_with(line, line / 2, [50, 52], rival_open=False)
    prices = [engine.choose(memory, 41, 20) for memory in (never_sold_out, sold_out_early, alone)]
    assert prices[0] < prices[1] < prices[2]


def test_beats_the_one_price_and_the_copy_bot_in_a_small_exam():
    results = [exam.examine(number, exam.ENGINE_FILE, seed=1, seasons=10) for number in range(8)]
    total = {name: np.nanmean([r[name].mean() for r in results]) for name in ("engine", "one price")}
    assert total["engine"] > 1.05 * total["one price"]
    with_rival = [r for r in results if r["rival"] != "none"]
    assert sum(r["engine"].sum() - r["copy"].sum() for r in with_rival) > 0


def test_time_per_price():
    start = time.perf_counter()
    play(fresh_engine(), MARKET, undercut_rival(), 20)
    assert (time.perf_counter() - start) / 2000 < 0.01  # the competition allows 0.2 seconds
