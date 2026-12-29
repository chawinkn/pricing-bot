import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import * as rules from '../../web/rules.js';

const { DAYS, SEATS, LOWEST_PRICE, HIGHEST_PRICE, sellDay, playSeason, pace } = rules;
const data = JSON.parse(readFileSync(new URL('../../web/data.json', import.meta.url)));
const seasons = data.markets.flatMap((market) => market.seasons);
const PRICES = Array.from({ length: HIGHEST_PRICE }, (_, i) => i + LOWEST_PRICE);
const atPrice = (days, price) => playSeason(days, () => price);
const moneyOfMarket = (market, price) =>
  market.seasons.reduce((sum, season) => sum + atPrice(season.customers, price).money, 0);

test('the data matches the rules', () => {
  assert.deepEqual(
    [data.seats, data.days, data.lowestPrice, data.highestPrice],
    [SEATS, DAYS, LOWEST_PRICE, HIGHEST_PRICE],
  );
  assert.equal(seasons.length, 180);
});

test("the engine's prices give its saved sales and money", () => {
  for (const { customers, engine } of seasons) {
    const replay = playSeason(customers, (day) => engine.prices[day - 1]);
    // The replay stops at the sell-out; the saved sales go on with zeros.
    const sales = engine.sales.map((_, i) => replay.sales[i] ?? 0);
    assert.deepEqual(sales, engine.sales);
    assert.equal(replay.money, engine.money);
  }
});

test('the best price of a season earns its money, and no other price earns more', () => {
  for (const { customers, best } of seasons) {
    assert.equal(atPrice(customers, best.price).money, best.money);
    for (const price of PRICES) assert.ok(atPrice(customers, price).money <= best.money);
  }
});

test('the best price of a market earns its money, and no other price earns more', () => {
  for (const market of data.markets) {
    assert.equal(moneyOfMarket(market, market.best.price), market.best.money);
    for (const price of PRICES) assert.ok(moneyOfMarket(market, price) <= market.best.money);
  }
});

test('a price equal to the highest price of a customer sells, one dollar more does not', () => {
  assert.equal(sellDay([50], 50, 80), 1);
  assert.equal(sellDay([50], 51, 80), 0);
  assert.equal(sellDay([0], 1, 80), 0);
});

test('sales stop at the seats that are left', () => {
  assert.equal(sellDay([90, 90, 90], 10, 2), 2);
  assert.equal(sellDay([90], 10, 0), 0);
});

test('the season ends on the sell-out day', () => {
  const days = Array.from({ length: DAYS }, () => Array(30).fill(100));
  const season = atPrice(days, 10);
  assert.deepEqual(season.sales, [30, 30, 20]);
  assert.equal(season.soldOutDay, 3);
  assert.equal(season.seatsSold, SEATS);
  assert.equal(season.money, 800);
});

test('a season with no sales lasts 100 days', () => {
  const season = atPrice(Array(DAYS).fill([]), 10);
  assert.equal(season.prices.length, DAYS);
  assert.equal(season.soldOutDay, null);
});

test('the pace counts empty seats or finds the sell-out day', () => {
  const after = (sales) => ({
    prices: sales.map(() => 50),
    sales,
    seatsSold: sales.reduce((a, b) => a + b, 0),
  });
  assert.deepEqual(pace(after(Array(10).fill(0))), { emptySeats: 80 });
  // Half a seat a day: 75 left, 45 more sell in 90 days.
  assert.deepEqual(pace(after([1, 0, 1, 0, 1, 0, 1, 0, 1, 0])), { emptySeats: 30 });
  assert.deepEqual(pace(after(Array(10).fill(2))), { soldOutDay: 40 });
  // Only the last 10 days count.
  assert.deepEqual(pace(after([20, ...Array(10).fill(0)])), { emptySeats: 60 });
  // Exactly enough for day 100 is a sell-out.
  assert.deepEqual(pace(after([60, ...Array(79).fill(0), ...Array(10).fill(1)])), { soldOutDay: 100 });
});
