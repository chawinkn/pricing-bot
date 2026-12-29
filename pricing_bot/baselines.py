"""Two simple pricing functions to compare an engine against."""

import numpy as np


def fixed_price(price):
    """Set the same price every day."""

    def p(season, day, prices, demand, rival_has_stock, info=None):
        return price, info

    return p


def copy_last_price(start=65.0):
    """Set the price that the rival set yesterday, and `start` when there isn't one."""

    def p(season, day, prices, demand, rival_has_stock, info=None):
        if prices is None or np.isnan(prices[1, -1]):
            return start, info
        return prices[1, -1], info

    return p
