// The rules of the game. No DOM here, so Node can run the same code as the page.

export const SEATS = 80;
export const DAYS = 100;
export const LOWEST_PRICE = 1;
export const HIGHEST_PRICE = 150;

export const clampPrice = (price) => Math.min(HIGHEST_PRICE, Math.max(LOWEST_PRICE, Math.round(price)));

// Each customer is the highest price at which they buy.
export function sellDay(customers, price, seatsLeft) {
  const buyers = customers.filter((highest) => highest >= price).length;
  return Math.min(buyers, seatsLeft);
}

export function newSeason() {
  return { prices: [], sales: [], money: 0, seatsSold: 0, soldOutDay: null };
}

export const isOver = (season) => season.soldOutDay !== null || season.prices.length === DAYS;

export function playDay(season, customers, price) {
  const sold = sellDay(customers, price, SEATS - season.seatsSold);
  season.prices.push(price);
  season.sales.push(sold);
  season.money += sold * price;
  season.seatsSold += sold;
  if (season.seatsSold === SEATS) season.soldOutDay = season.prices.length;
}

// `days` holds the customers of every day. `priceForDay` gets the day (from 1) and the season so far.
export function playSeason(days, priceForDay) {
  const season = newSeason();
  while (!isOver(season)) {
    const day = season.prices.length + 1;
    playDay(season, days[day - 1], priceForDay(day, season));
  }
  return season;
}

// Continue the sales of the last 10 days until day 100.
export function pace(season) {
  const day = season.prices.length;
  const recent = season.sales.slice(-10);
  const sold = recent.reduce((sum, n) => sum + n, 0);
  const seatsLeft = SEATS - season.seatsSold;
  // Both sides are multiplied by the number of recent days, to stay in whole numbers.
  const short = seatsLeft * recent.length - sold * (DAYS - day);
  if (short > 0) return { emptySeats: Math.ceil(short / recent.length) };
  return { soldOutDay: day + Math.ceil((seatsLeft * recent.length) / sold) };
}
