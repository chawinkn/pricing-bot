"""Read the competition log and split it into training and held-out competitions."""

import csv
import os
from dataclasses import dataclass, fields

import numpy as np

LOG_VARIABLE = "PRICING_LOG"
SEASONS = DAYS = 100


@dataclass(frozen=True)
class Matches:
    """One row per competition. The arrays have the shape (competitions, seasons, days)."""

    ids: np.ndarray
    opponents: np.ndarray
    prices: np.ndarray
    rival_prices: np.ndarray
    sales: np.ndarray
    rival_open: np.ndarray

    def pick(self, ids):
        rows = [list(self.ids).index(i) for i in ids]
        return Matches(*(getattr(self, field.name)[rows] for field in fields(self)))

    @property
    def stock_left(self):
        """Seats that the logged player still had at the start of each day."""
        return 80 - np.cumsum(self.sales, axis=2) + self.sales


def split(ids):
    """Sort the competition IDs and hold out every fourth one. Return (training, held out)."""
    ids = sorted(ids)
    held_out = ids[3::4]
    return [i for i in ids if i not in held_out], held_out


def load(path=None):
    path = path or os.environ.get(LOG_VARIABLE)
    if not path:
        raise SystemExit(f"Give the path of the competition CSV with --log or {LOG_VARIABLE}.")
    with open(path, newline="") as file:
        rows = list(csv.DictReader(file))
    opponent_of = {row["competition_id"]: row["competitor_id"] for row in rows}
    ids = sorted(opponent_of)
    row_of = {competition: i for i, competition in enumerate(ids)}
    index = np.array(
        [
            (row_of[r["competition_id"]], int(r["selling_season"]) - 1, int(r["selling_period"]) - 1)
            for r in rows
        ]
    ).T

    def column(name, convert):
        out = np.full((len(ids), SEASONS, DAYS), np.nan)
        out[tuple(index)] = [convert(row[name]) for row in rows]
        if np.isnan(out).any():
            raise ValueError(f"{path}: some values of {name} are missing")
        return out

    return Matches(
        ids=np.array(ids),
        opponents=np.array([opponent_of[i] for i in ids]),
        prices=column("price", float),
        rival_prices=column("price_competitor", float),
        sales=column("demand", float),
        rival_open=column("competitor_has_capacity", lambda text: text == "True") == 1,
    )
