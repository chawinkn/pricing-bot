# pricing-bot

[Play the pricing game in your browser](https://chawinkn.com/pricing-bot/).

A pricing engine and a simulated market to test it in: limited stock, a deadline, and one price decision per day. The market is fitted to match logs of the Dynamic Pricing Competition (2023).

By default, you have 80 seats to sell in 100 days. Unsold seats are worth nothing.

## How the market works

1. Each day, a random number of customers arrive: 2.6 on average on day 1, rising in a straight line to 4.2 on day 100.
2. Each customer has a private value for your seat and a separate value for the rival's seat. Values average $59.51 and typically differ from that by $15.23 (one standard deviation).
3. The customer buys the seat with the larger gain, which is value minus price. If neither gain is above zero, the customer leaves.

These four numbers are the whole demand model. They are in `pricing_bot/demand.json`, so the market runs without the competition log.

## Run it

You need Python 3.12 and [uv](https://docs.astral.sh/uv/).

```sh
uv sync
uv run pytest
uv run python -m pricing_bot.run                    # no rival
uv run python -m pricing_bot.run --rival undercut   # or: copy
uv run python -m pricing_bot.run --rival undercut --engine pricing_bot/engine.py
```

To see the options, such as `--seasons`, `--seed`, `--stock`, and `--days`, add `--help`.

These commands need the competition log, which isn't in this repository because its site states no license. Replace `LOG_PATH` with the path of `duopoly_competition_details.csv`:

```sh
export PRICING_LOG=LOG_PATH
uv run python -m pricing_bot.run --rival replay     # rival prices from one training match
uv run python -m pricing_bot.fit                    # fit the four numbers again
uv run python -m pricing_bot.check                  # compare the market with the log
```

## Plug in an engine

Write a Python file with a function `p` that has the competition's signature:

```python
def p(
    current_selling_season,                     # 1, 2, 3, ...
    selling_period_in_current_season,           # the day: 1 to 100
    prices_historical_in_current_season,        # row 0: your prices, row 1: the rival's
    demand_historical_in_current_season,        # your sales on each past day
    competitor_has_capacity_current_period_in_current_season,  # True or False
    information_dump=None,                      # whatever you returned the day before
):
    return 65.0, information_dump
```

Then run it next to the baselines:

```sh
uv run python -m pricing_bot.run --engine my_engine.py --rival undercut
```

- On day 1, both history arrays and `information_dump` are `None`, as in the competition. To remember something between seasons, store it in a module variable or a file.
- After the last day, `p` is called once more to show the last day's sales. The market ignores that price.
- Without a rival, row 1 of the prices is `NaN` and the rival has no capacity.
- A seed always produces the same customers, whatever prices you set. To compare two engines, use the same seed.

To describe another product, change the settings in Python. This example is 20 hotel rooms sold over 10 days, with made-up demand numbers:

```python
from pricing_bot.baselines import fixed_price
from pricing_bot.market import Demand, Market
from pricing_bot.run import play

hotel = Market(Demand(arrivals_start=4, arrivals_end=8, value_mean=90, value_sd=25), stock=20, days=10)
print(play(fixed_price(80), hotel, seasons=100).mean)
```

## How the engine works

The engine is in `pricing_bot/engine.py`. It starts in a market that it knows nothing about, and it works in three steps: remember, guess, and choose.

### 1. Remember

Every day, it writes down yesterday's price, the rival's price, and how many seats sold. It skips days that start with five or fewer seats, because then the stock limits the sales.

### 2. Guess

It guesses how many seats would sell at each price on each day. The whole guess is four numbers:

- How many customers come per day.
- What a seat is worth to a typical customer.
- How much that value changes from the first day to the last.
- How much customers differ from each other.

The engine moves the four numbers until they explain the sales of the last 20 seasons as well as possible. Statisticians call this a Poisson regression. It does this every day in the first season, and then once at the start of each season.

The engine also tracks how unsure it is. From the second season on, it doesn't use its best guess directly. It picks a random guess near the best one and uses it for the whole season. When it's unsure, "near" is wide, so it tries prices that it wouldn't try otherwise. As it gets surer, the random guess moves closer to the best one. This idea is called Thompson sampling.

### 3. Choose

Every day, for every price from $1 to $150, it asks: "If I kept this price until the last day, how much would I earn?" It can't sell more seats than it has left, so the answer is the price times the smaller of two numbers: seats wanted and seats left. It sets the price with the highest answer, and asks again the next day.

Two rules cover the rival. The engine expects the rival to keep its last seen distance from the engine's price. It also expects the rival to sell out on its usual day, which is the average over past seasons.

### One day as an example

This is day 61 of season 5 in the default market, with a rival that is always $1 cheaper (seed 1). The engine has 37 seats and 40 days left:

| If the price stays at | Seats wanted | Seats sold | Earns |
|---|---|---|---|
| $60 | 44.3 | 37.0 | $2,220 |
| $65 | 40.5 | 37.0 | $2,405 |
| **$69** | **36.5** | **36.5** | **$2,518** |
| $75 | 29.0 | 29.0 | $2,176 |
| $80 | 22.2 | 22.2 | $1,776 |

At $65, the engine would sell out too early and too cheaply. At $75, about eight seats would stay empty. So it sets $69. If sales are then slower than expected, too many seats are left for the days that remain, and the price falls. If sales are faster, the price rises.

### What the engine assumes

- It has 80 seats and 100 days, as in the competition. For another product, change `SEATS` and `DAYS` at the top of the file.
- The best price is between $1 and $150.
- Seasons are mostly alike. After a large, sudden fall in what customers pay, the engine can go up to 20 seasons without a sale, until it has forgotten the old seasons.
- Fewer customers buy when its price rises, or when the rival is cheaper.
- The same number of customers come each day. If more come late in the season, the engine explains that with a value that rises during the season.
- Its start guess is deliberately rough: about two customers per seat, and a typical value of $50. The $50 comes from the competition's rules, which say that prices above $100 sell almost nothing. That isn't always true in the exam.
- It doesn't plan how its price changes the rival's behavior or the day when the rival sells out.

## Play against the engine

The page in `web/` lets anyone play three seasons against the engine. You and the engine face the same customers, in separate copies of the market. To open it, run this command and go to `http://localhost:8000`:

```sh
python3 -m http.server 8000 -d web
```

The page is plain HTML, CSS, and JavaScript, with no build step and no requests to other sites. The design is in `DESIGN.md`.

The page doesn't contain a copy of the engine. A script plays the real engine in 60 markets for three seasons, and saves its prices, its sales, and the customers in `web/data.json`. The markets are numbers 0 to 59 of the exam's market maker with seed 10, without rivals. None were left out. To make the file again after a change to the engine or the market, run the script:

```sh
uv run python -m pricing_bot.web_data
```

The page's selling code is in `web/rules.js`. A test replays the engine's saved prices through it and gets exactly the saved sales and money in all 180 seasons. To run it, you need Node.js 22.7 or later:

```sh
node --test tests/web/rules.test.mjs
node tests/web/players.mjs
```

The second command plays three scripted players in all 60 markets, to check that the game is fair to play. It counts how often each one earns more than the engine:

| Player | Wins season 1 | Wins over three seasons |
|---|---|---|
| Random fixed price from $20 to $120 | 7.7% | 4.1% |
| Starts at $60, and moves the price by $5 every 10 days: up if sales are ahead of an even schedule, down if they're behind | 18.3% | 1.7% |
| Best single price, chosen in hindsight | 100.0% | 88.3% |

In season 1, the last player uses the best price of that season. Over three seasons, it uses the one price that earns the most in all three together.

So a simple rule can win a season, but it rarely wins the total over three, because the engine learns the market and the rule doesn't. People can also learn, and they see the engine's prices after each season, so these numbers don't predict how often a person wins.

## The exam

The exam plays an engine in many markets that it has never seen, and compares it with simple alternatives. The settings below were committed before the engine was written, and they stay as they are.

Each market has 80 seats and 100 days. A seed decides everything else:

| Setting | Range (every value is equally likely) |
|---|---|
| Average value of a seat to a customer | $35 to $85 |
| Spread of the values (standard deviation) | 20% to 35% of the average value |
| Customers in a season | 200 to 500 |
| Last-day arrivals divided by first-day arrivals | 1 to 2 |
| Rival | None, $1 below your last price, 10% below it, a copy of it, or one fixed price at 70% to 120% of the average value |

Rivals that follow your price start each season at $65, so their first price says nothing about the market.

Half of the markets have a different kind of customer, in two groups:

- Tourists value a seat 15% to 35% less than the average value, and business travelers value it more by the same share. The spread is a share of the group's own average.
- Tourists come early and business travelers come late. Business travelers are 10% to 30% of the customers on day 1 and 70% to 90% on day 100, with a straight line between.

The engine sees only the arguments of `p(...)`. It's compared with three players that meet the same customers:

1. **One price:** $60 in every market. This price earned the most over 400 practice markets (seed 99).
2. **Copy:** the rival's last price. It plays only in markets with a rival.
3. **Hindsight:** the best single price for each market, chosen after the fact. Nobody could know it in advance, so it's for information only.

To run the exam, or to find the one price again, use these commands:

```sh
uv run python -m pricing_bot.exam --seed 1 --markets 100 --seasons 100
uv run python -m pricing_bot.exam --tune --seed 99 --markets 400
```

Seeds 1 to 99 are for practice. The 95% intervals treat each market as one sample, because seasons in the same market aren't independent.

## Results

### The engine in the practice exam

The engine passes the practice exam. These are the results of seed 7, with 100 markets and 100 seasons in each. In brackets is the 95% interval over markets:

| | Engine | Against one price ($60) | Against copying the rival | Against the best price in hindsight |
|---|---|---|---|---|
| **All markets** | **$5,252** | **+43.6% (±5.5)** | **+54.5% (±8.5)** | **+1.2% (±0.2)** |
| One kind of customer | $5,129 | +45.0% (±7.8) | +51.1% (±11.3) | +1.5% (±0.2) |
| Two groups | $5,376 | +42.3% (±7.9) | +58.8% (±13.0) | +0.9% (±0.4) |
| Season 1 | $4,900 | +33.3% (±5.5) | +44.2% (±8.6) | -6.3% (±1.7) |
| Seasons 2 to 5 | $5,061 | +38.6% (±5.7) | +48.8% (±8.6) | -2.1% (±1.1) |
| Seasons 6 to 20 | $5,256 | +43.8% (±5.6) | +54.6% (±8.5) | +1.0% (±0.4) |
| Seasons 21 to 100 | $5,266 | +43.9% (±5.5) | +54.9% (±8.5) | +1.5% (±0.2) |

Seed 8 gives +40.7% (±5.4), +73.6% (±11.6), and +1.5% (±0.2) for all markets. The engine takes 0.07 milliseconds per price on average. The competition allows 200.

How to read these numbers:

- **The last column is the hardest comparison.** One price for every market is easy to beat, because a typical customer pays $35 in some markets and $85 in others. Most of the 40% comes from finding the right price level.
- **The engine needs about five seasons.** In season 1, it earns about 6% less than the best single price. Later, it earns slightly more, because it changes its price from day to day.
- **This is a simulation.** The markets are simpler than real ones, so the results don't predict real revenue.
- **The intervals are for the difference in dollars,** shown as a share of the other player's mean. An interval for the percentage itself is wider: ±7.3 instead of ±6.6 against one price, and ±23.7 instead of ±15.1 against copying, in a check with 60 markets.
- **The engine learns only near the prices that it sets.** Its guess about a much lower or higher price can be far off.
- **Some markets outside the exam defeat it.** In one test, 20% of the customers paid about $149 and the rest about $21, on every day of the season. The engine learned only about the larger group and earned 29% of what the best single price earns.

### Baselines

Mean revenue per season with a 95% interval, over 100 seasons with seed 1:

| Rival | Fixed price of $65 | Copy the rival's last price |
|---|---|---|
| None | $5,200 ± 0 | Not applicable |
| Undercuts you by $1 | $5,198 ± 4 | $3,886 ± 26 |
| Copies you | $5,197 ± 5 | $5,197 ± 5 |
| Replayed from the log (one match) | $5,192 ± 9 | $4,492 ± 97 |

At $65, you almost always sell all 80 seats, so revenue is 80 × $65 with almost no spread.

### Does the market match the log?

**The main check fails.** The replay plays the logged player's prices and the logged rival prices in the market. On the 13 held-out competitions, its mean revenue per season is 5.7% too low (95% interval: ±0.8 points). The limit was 5%.

| Held-out competitions | Real | Replay | Error | One day ahead |
|---|---|---|---|---|
| **All 13** | **$4,548** | **$4,287** | **-5.7%** | **+0.3%** |

| Seats sold per season | Real | Replay | Error | One day ahead |
|---|---|---|---|---|
| **Days 1-100** | **80.0** | **78.1** | **-2.3%** | **+0.1%** |
| Days 1-20 | 18.2 | 18.2 | +0.1% | -0.1% |
| Days 21-40 | 21.8 | 21.7 | -0.8% | -0.8% |
| Days 41-60 | 14.2 | 14.0 | -1.6% | -0.1% |
| Days 61-80 | 13.6 | 12.7 | -6.4% | -1.2% |
| Days 81-100 | 12.2 | 11.6 | -4.8% | +3.7% |

The likely cause is the replay, not the demand numbers:

- **The logged player set its prices to fit its own remaining seats.** The replay has other customers, so the same prices no longer fit. Seats run out too early, or are left over at the end.
- **A correct market fails in the same way.** When a seller that tracks its stock plays in this market, and its log is replayed in the same market, the replay is about 6% too low. The test `test_replay_runs_low_when_prices_follow_sales` shows this effect.
- **Day by day, the market is close.** The last column starts each day from the logged stock, so the stock can't drift. It isn't a replacement for the main check, because it doesn't test a whole season.

The held-out competitions have been used once. On the 39 training competitions, the replay error is -5.9% and the one-day-ahead error is +0.5%.

## Limits

- **Few independent seasons.** The log has 52 matches, but sales luck on the same season and day is correlated between matches (0.4 on average). The organizers' simulator probably reused its random numbers. The 5,200 logged seasons are therefore worth only a few hundred independent ones. The held-out matches also share part of their luck with the training matches, so they are a weaker test than they look.
- **One player's view.** The log shows sales for one player only. The market assumes that the rival's customers behave like yours. One check supports this: for the four rivals that almost always sell out, the market expects 80 to 82 rival seats sold by the logged sell-out day, and the real number is 80.
- **High prices are uncertain.** The training matches have only about 260 sales above $95, and the market expects about 20% too many there.
- **Simple rivals.** The undercut and copy rivals follow one fixed rule and don't plan or learn.
- **Lost sales.** If more customers choose a seller than it has seats left that day, the extra customers leave. They don't go to the other seller.
- **The interval assumes that seasons are independent.** An engine that learns between seasons breaks that assumption.
