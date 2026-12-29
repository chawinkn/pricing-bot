import { drawChart } from './chart.js';
import { SEATS, clampPrice, isOver, newSeason, pace, playDay, playSeason } from './rules.js';

const DAY_MS = 350;
const FIRST_PRICE = 60;
const SEASONS = 3;

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const dollars = (amount) => `$${amount.toLocaleString('en-US')}`;
const seatCount = (n) => `${n} ${n === 1 ? 'seat' : 'seats'}`;

const board = $('#board');
const slider = $('#price-slider');

let data;
let unplayed = [];
let marketNumber;
let finished; // the seasons played in this market, each as { you, engine }
let season; // the player's season in progress
let speed = 1;
let paused = false;
let timer; // runs until the next day starts
let timerStart;
let dayPassed = 0; // the share of the current day that passed before the timer started
let settling;
let dragging = false; // a finger or the mouse holds the slider
let heldPrice = null; // the price to keep while a drag from the last season goes on

// The second tap of a double-tap must not reach the next screen, so the board ignores touch and
// mouse for a moment. The keyboard still works.
function ignorePointers() {
  clearTimeout(settling);
  board.classList.add('settling');
  settling = setTimeout(() => board.classList.remove('settling'), 400);
}

function show(view) {
  if ($(`#${view}`).hidden) ignorePointers();
  for (const id of ['start', 'running', 'result']) $(`#${id}`).hidden = id !== view;
  // The player has nothing to read below the board during a season.
  for (const part of $$('main > section, footer')) part.hidden = view === 'running';
  board.classList.toggle('plain', view === 'result');
}

const announce = (text) => { $('#announcer').textContent = text; };

// --- Price ---

function setPrice(price) {
  const value = clampPrice(price);
  slider.value = value;
  slider.setAttribute('aria-valuetext', dollars(value));
  slider.style.setProperty('--filled', (value - slider.min) / (slider.max - slider.min));
  $('#price-value').textContent = dollars(value);
}

// --- Start ---

function newMarket() {
  if (unplayed.length === 0) unplayed = data.markets.map((_, i) => i);
  [marketNumber] = unplayed.splice(Math.floor(Math.random() * unplayed.length), 1);
  finished = [];
  setSpeed(1);
  setPrice(FIRST_PRICE);
  $('#start-price').append($('#price'));
  $('#result').replaceChildren();
  announce('');
  show('start');
}

// --- Season ---

function startSeason() {
  season = newSeason();
  paused = false;
  // The price control may be inside the last result, so move it out first. Then remove the result,
  // so that nothing about the engine stays on the page.
  $('#running-price').append($('#price'));
  $('#result').replaceChildren();
  announce('');
  $('#market-name').textContent = `Market ${marketNumber + 1} of ${data.markets.length}`;
  $$('.gates li').forEach((gate, i) => {
    if (i === finished.length) gate.setAttribute('aria-current', 'step');
    else gate.removeAttribute('aria-current');
  });
  $('#pause').textContent = 'Pause';
  show('running');
  runDay();
  window.scrollTo(0, 0);
  slider.focus({ preventScroll: true });
}

function schedule() {
  timerStart = performance.now();
  timer = setTimeout(runDay, (DAY_MS * (1 - dayPassed)) / speed);
}

// Stop the timer and keep the part of the day that has passed, so a pause or a speed switch
// doesn't lose it.
function holdDay() {
  if (!timer) return;
  clearTimeout(timer);
  timer = undefined;
  dayPassed = Math.min(1, dayPassed + ((performance.now() - timerStart) * speed) / DAY_MS);
}

// The price on the control when a day starts is the price of that day.
function runDay() {
  timer = undefined;
  dayPassed = 0;
  if (isOver(season)) return endSeason();
  const { customers } = data.markets[marketNumber].seasons[finished.length];
  playDay(season, customers[season.prices.length], Number(slider.value));
  renderDay();
  if (season.soldOutDay !== null) return endSeason();
  if (!paused) schedule();
}

function renderDay() {
  const day = season.prices.length;
  const left = SEATS - season.seatsSold;
  $('#day').textContent = day;
  $('#seats-left').textContent = left;
  $('#money').textContent = dollars(season.money);
  $$('#seats > span').forEach((seat, i) => seat.classList.toggle('sold', i < season.seatsSold));
  renderBars();
  $('#pace').textContent = paceSentence();
  if (day % 20 === 0) announce(`Day ${day}. ${seatCount(left)} left. Money ${dollars(season.money)}.`);
}

function renderBars() {
  const recent = season.sales.slice(-10);
  const tallest = Math.max(6, ...recent);
  $$('#bars > li').forEach((bar, i) => {
    const sold = recent[i - (10 - recent.length)]; // the newest day is on the right
    bar.style.setProperty('--height', (sold ?? 0) / tallest);
    bar.textContent = sold ?? '';
  });
}

function paceSentence() {
  if (season.prices.length < 5) return 'Watch the first days, then change the price.';
  const { emptySeats, soldOutDay } = pace(season);
  if (soldOutDay) return `At this pace, you sell out on day ${soldOutDay}.`;
  return `At this pace, ${seatCount(emptySeats)} ${emptySeats === 1 ? 'stays' : 'stay'} empty.`;
}

function setSpeed(value) {
  speed = value;
  for (const button of $$('[data-speed]')) button.setAttribute('aria-pressed', Number(button.dataset.speed) === speed);
}

function setPaused(value) {
  paused = value;
  $('#pause').textContent = paused ? 'Resume' : 'Pause';
  if (paused) holdDay();
  else schedule();
}

// --- Result ---

function headline(yours, engines, when) {
  const gap = dollars(Math.abs(yours - engines));
  if (yours > engines) return `You earned ${gap} more than the engine ${when}.`;
  if (yours < engines) return `The engine earned ${gap} more than you ${when}.`;
  return `You and the engine earned the same ${when}.`;
}

const rowDetail = ({ seatsSold, soldOutDay }) =>
  `${seatCount(seatsSold)} sold${soldOutDay ? `, sold out on day ${soldOutDay}` : ''}`;

const copy = (id) => $(`#${id}`).content.cloneNode(true);
const fill = (root, slot, text) => { $(`[data-slot="${slot}"]`, root).textContent = text; };

function endSeason() {
  clearTimeout(timer);
  if (dragging) heldPrice = Number(slider.value);
  const { seasons } = data.markets[marketNumber];
  const { customers, engine: saved, best } = seasons[finished.length];
  const engine = playSeason(customers, (day) => saved.prices[day - 1]);
  finished.push({ you: season, engine });
  const number = finished.length;

  const view = copy('result-template');
  const title = headline(season.money, engine.money, `in season ${number}`);
  for (const [name, seller] of [['you', season], ['engine', engine]]) {
    fill(view, `${name}-money`, dollars(seller.money));
    fill(view, `${name}-detail`, rowDetail(seller));
  }
  fill(view, 'best-money', dollars(best.money));
  fill(view, 'best-detail', `$${best.price} all season. For comparison only, because nobody could know it before the season.`);

  // After the last season, the answer to the whole game comes first, above that season.
  const total = number === SEASONS ? totalHeadline() : '';
  $('#headline', view).textContent = total || title;
  if (total) {
    $('[data-slot="next"]', view).remove();
    $('.result-body', view).prepend(totals());
  } else {
    const next = copy('next-template');
    $('[data-action]', next).textContent = `Start season ${number + 1}`;
    // The last price is often a clearance price, so the player can change it before it sells.
    $('[data-slot="price"]', next).append($('#price'));
    $('[data-slot="next"]', view).append(next);
  }

  $('#result').replaceChildren(view);
  show('result');
  drawChart($('#result .chart'), season, engine);

  const soldOut = season.soldOutDay ? `You sold out on day ${season.soldOutDay}. ` : '';
  announce(`${total} ${soldOut}${title}`.trim());
  window.scrollTo(0, 0);
  $('#headline').focus({ preventScroll: true });
}

const sum = (name) => finished.reduce((total, result) => total + result[name].money, 0);
const totalHeadline = () => headline(sum('you'), sum('engine'), 'over three seasons');

function totals() {
  const view = copy('totals-template');
  const rows = finished.map((result, i) => [i + 1, result.you.money, result.engine.money]);
  rows.push(['Total', sum('you'), sum('engine')]);
  for (const [label, yours, engines] of rows) {
    const row = $('tbody', view).insertRow();
    const header = document.createElement('th');
    header.scope = 'row';
    header.textContent = label;
    row.append(header);
    row.insertCell().textContent = dollars(yours);
    row.insertCell().textContent = dollars(engines);
  }

  const { best } = data.markets[marketNumber];
  fill(view, 'total-best-money', dollars(best.money));
  fill(view, 'total-best-detail', `$${best.price} in all three seasons. For comparison only, because nobody could know it in advance.`);
  return view;
}

// --- Events ---

// The slider moves into the result, where a finger that still drags it would change the price.
slider.addEventListener('input', () => setPrice(heldPrice ?? Number(slider.value)));
slider.addEventListener('pointerdown', () => {
  dragging = true;
  heldPrice = null;
});
for (const type of ['pointerup', 'pointercancel']) {
  window.addEventListener(type, () => {
    dragging = false;
    heldPrice = null;
  });
}
for (const button of $$('[data-step]')) {
  button.addEventListener('click', () => {
    setPrice(Number(slider.value) + Number(button.dataset.step));
    // The slider says its own value, but the buttons need the live region.
    announce(`Your price ${dollars(Number(slider.value))}`);
  });
}
$('#start-button').addEventListener('click', startSeason);
$('#pause').addEventListener('click', () => setPaused(!paused));
for (const button of $$('[data-speed]')) {
  button.addEventListener('click', () => {
    holdDay(); // at the old speed
    setSpeed(Number(button.dataset.speed));
    if (!paused) schedule();
  });
}
$('#result').addEventListener('click', (event) => {
  const action = event.target.dataset.action;
  if (action === 'next-season') startSeason();
  if (action === 'new-market') {
    newMarket();
    window.scrollTo(0, 0);
    slider.focus({ preventScroll: true });
  }
});
document.addEventListener('visibilitychange', () => {
  if (document.hidden && !$('#running').hidden) setPaused(true);
});

// --- Load ---

for (let i = 0; i < SEATS; i++) $('#seats').append(document.createElement('span'));
for (let i = 0; i < 10; i++) $('#bars').append(document.createElement('li'));
setPrice(FIRST_PRICE);

try {
  const response = await fetch('data.json');
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  data = await response.json();
  newMarket();
  $('#start-button').disabled = false;
} catch {
  const sentence = document.createElement('p');
  sentence.textContent = "The game can't load its data right now, so try reloading the page.";
  board.replaceChildren(sentence);
}
