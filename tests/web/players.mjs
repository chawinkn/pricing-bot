// Scripted players in all 60 markets. A player beats the engine with strictly more money.
import { readFileSync } from 'node:fs';
import { DAYS, SEATS, clampPrice, playSeason } from '../../web/rules.js';

const { markets } = JSON.parse(readFileSync(new URL('../../web/data.json', import.meta.url)));
const mean = (numbers) => numbers.reduce((a, b) => a + b, 0) / numbers.length;

// A result is the money of each of the three seasons in one market.
const fixedPrice = (market, price) =>
  market.seasons.map((season) => playSeason(season.customers, () => price).money);

function schedulePlayer(market) {
  let price = 60;
  const adjust = (season) => {
    const day = season.prices.length;
    if (day === 0 || day % 10 !== 0) return;
    // Sold against 0.8 seats a day, in whole numbers.
    const ahead = Math.sign(season.seatsSold * DAYS - SEATS * day);
    price = clampPrice(price + 5 * ahead);
  };
  return market.seasons.map(({ customers }) => {
    const season = playSeason(customers, (day, soFar) => {
      adjust(soFar);
      return price;
    });
    // A season that ends on a multiple of 10 changes the price for the next one.
    // A season that ends on any other day doesn't change the price again.
    adjust(season);
    return season.money;
  });
}

const engine = markets.map((market) => market.seasons.map((season) => season.engine.money));
const total = (money) => money.reduce((a, b) => a + b, 0);

// For each market, a player is a list of equally likely results.
const players = {
  'Random fixed price': markets.map((market) =>
    Array.from({ length: 101 }, (_, i) => fixedPrice(market, 20 + i))),
  'Schedule player': markets.map((market) => [schedulePlayer(market)]),
  // Only season 1 here. The total over three seasons uses another price, see below.
  'Best single price in hindsight': markets.map((market) => [[
    playSeason(market.seasons[0].customers, () => market.seasons[0].best.price).money,
  ]]),
};
const hindsightTotals = markets.map((market) => total(fixedPrice(market, market.best.price)));

const percent = (share) => `${(100 * share).toFixed(1)}%`;
const dollars = (money) => `$${Math.round(money).toLocaleString('en-US')}`;

const rows = Object.entries(players).map(([name, results]) => {
  const isHindsight = name === 'Best single price in hindsight';
  const season1 = (result) => result[0];
  const three = isHindsight ? (result, i) => hindsightTotals[i] : (result) => total(result);
  const wins = (money, engineMoney) =>
    mean(results.map((options, i) => mean(options.map((r) => Number(money(r, i) > engineMoney(i))))));
  const average = (money) =>
    mean(results.map((options, i) => mean(options.map((r) => money(r, i)))));
  return {
    player: name,
    'beats, season 1': percent(wins(season1, (i) => engine[i][0])),
    'beats, 3 seasons': percent(wins(three, (i) => total(engine[i]))),
    'money, season 1': dollars(average(season1)),
    'money, 3 seasons': dollars(average(three)),
  };
});
rows.push({
  player: 'Engine',
  'beats, season 1': '-',
  'beats, 3 seasons': '-',
  'money, season 1': dollars(mean(engine.map((money) => money[0]))),
  'money, 3 seasons': dollars(mean(engine.map(total))),
});
console.table(rows);
