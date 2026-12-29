import json

import numpy as np
import pytest

from pricing_bot import web_data
from pricing_bot.exam import ENGINE_FILE, make_market
from pricing_bot.run import load_engine, play


@pytest.fixture(scope="module")
def saved():
    return json.loads(web_data.DATA_FILE.read_text())


def test_highest_price_gives_the_same_decisions_as_the_value():
    values = np.array([-3.0, 0.5, 1.0, 1.01, 59.99, 60.0, 60.01, 149.5, 400.0])
    limits = np.array(sorted(np.clip(np.ceil(values) - 1, 0, 150)))
    assert web_data.highest_price(values) == limits[::-1].tolist()
    for price in range(1, 151):
        assert (limits >= price).tolist() == (values - price > 0).tolist()


def test_the_file_is_what_the_engine_really_does(saved):
    """Make the data again from the current engine and market, and compare it with the file."""
    assert web_data.make_data() == saved


def test_every_market_is_there_in_order(saved):
    assert len(saved["markets"]) == 60
    assert all(len(market["seasons"]) == 3 for market in saved["markets"])
    for number in (0, 31, 59):
        market = make_market(saved["seed"], number)[0]
        engine = play(load_engine(ENGINE_FILE), market, None, 3, [saved["seed"], number, 1])
        for season, expected in zip(saved["markets"][number]["seasons"], engine.revenue):
            assert season["engine"]["money"] == expected


def test_saved_customers_explain_the_saved_sales(saved):
    for market in saved["markets"]:
        for season in market["seasons"]:
            left = saved["seats"]
            money = 0
            engine = season["engine"]
            for limits, price, sold in zip(season["customers"], engine["prices"], engine["sales"], strict=True):
                assert sold == min(sum(limit >= price for limit in limits), left)
                left -= sold
                money += sold * price
            assert money == engine["money"]
            assert engine["money"] <= saved["seats"] * saved["highestPrice"]


def test_the_best_price_beats_every_other_single_price(saved):
    season = saved["markets"][7]["seasons"][1]
    money = []
    for price in range(1, 151):
        wanted = sum(sum(limit >= price for limit in limits) for limits in season["customers"])
        money.append(price * min(wanted, 80))
    assert season["best"] == {"price": 1 + int(np.argmax(money)), "money": max(money)}
