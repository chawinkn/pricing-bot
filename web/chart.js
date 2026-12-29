// The only chart: both price lines of one season as SVG, drawn at the real width of the page.
import { DAYS } from './rules.js';

const HEIGHT = 260;
const LABEL_GAP = 20; // one line of text

// The room around the lines at 16 px text. It grows with the reader's text size.
function margins(plot) {
  const scale = parseFloat(getComputedStyle(plot).fontSize) / 16;
  return { top: 12 * scale, right: 64 * scale, bottom: 28 * scale, left: 44 * scale, gap: LABEL_GAP * scale };
}

function svg(tag, attributes, text) {
  const element = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
  if (text !== undefined) element.textContent = text;
  return element;
}

const priceText = (season, day) => (season.prices[day - 1] ? `$${season.prices[day - 1]}` : 'sold out');

// A step line: each day covers one step, and the line stops after the last day of the season.
function stepPath(prices, x, y) {
  return prices
    .map((price, i) => `${i ? 'V' : `M${x(0)},`}${y(price)}H${x(i + 1)}`)
    .join('');
}

// Names at the line ends. If two would touch, move them apart around their middle.
function placeLabels(labels, { top, right, gap }, bottom) {
  const [upper, lower] = [...labels].sort((a, b) => a.y - b.y);
  if (Math.abs(upper.x - lower.x) >= right || lower.y - upper.y >= gap) return;
  const middle = (upper.y + lower.y) / 2;
  upper.y = Math.min(Math.max(middle - gap / 2, top), bottom - gap);
  lower.y = upper.y + gap;
}

function render(plot, sellers) {
  const width = plot.clientWidth;
  if (!width) return;
  const margin = margins(plot);
  const highest = Math.max(...sellers.flatMap(({ season }) => season.prices));
  const step = highest > 100 ? 50 : 25;
  const max = Math.ceil(highest / step) * step;
  const right = width - margin.right;
  const bottom = HEIGHT - margin.bottom;
  const x = (day) => margin.left + (day / DAYS) * (right - margin.left);
  const y = (price) => bottom - (price / max) * (bottom - margin.top);

  const root = svg('svg', { width, height: HEIGHT, 'aria-hidden': 'true' });
  for (let price = 0; price <= max; price += step) {
    root.append(
      svg('line', { class: 'grid', x1: margin.left, x2: right, y1: y(price), y2: y(price) }),
      svg('text', { x: margin.left - 4, y: y(price), class: 'y-label' }, `$${price}`),
    );
  }
  // Large text has room for fewer days.
  const days = right - margin.left > 6 * margin.bottom ? [1, 25, 50, 75, 100] : [1, 50, 100];
  for (const day of days) {
    root.append(svg('text', { x: x(day - 0.5), y: HEIGHT - 6, class: 'x-label' }, day));
  }
  root.append(svg('line', { class: 'cursor', y1: margin.top, y2: bottom }));

  const labels = sellers.map(({ name, season }) => {
    const end = x(season.prices.length);
    const price = y(season.prices.at(-1));
    const kind = name.toLowerCase();
    root.append(svg('path', { class: `line ${kind}`, d: stepPath(season.prices, x, y) }));
    if (season.soldOutDay) root.append(svg('circle', { class: `dot ${kind}`, cx: end, cy: price, r: 4 }));
    return { name, x: end + 8, y: price };
  });
  placeLabels(labels, margin, bottom);
  for (const label of labels) {
    root.append(svg('text', { x: label.x, y: label.y, class: 'end-label' }, label.name));
  }
  plot.replaceChildren(root);
}

export function drawChart(figure, you, engine) {
  const plot = figure.querySelector('.plot');
  const readout = figure.querySelector('.readout');
  const sellers = [{ name: 'You', season: you }, { name: 'Engine', season: engine }];
  let day = 1;

  function moveTo(next, showCursor = true) {
    day = Math.min(DAYS, Math.max(1, next));
    const text = `Day ${day}: you ${priceText(you, day)}, engine ${priceText(engine, day)}`;
    plot.setAttribute('aria-valuenow', day);
    plot.setAttribute('aria-valuetext', text);
    readout.textContent = showCursor ? text : 'Touch or point at the chart to read a day.';
    plot.classList.toggle('reading', showCursor);
    const cursor = plot.querySelector('.cursor');
    const { left, right } = margins(plot);
    const x = left + ((day - 0.5) / DAYS) * (plot.clientWidth - left - right);
    cursor.setAttribute('x1', x);
    cursor.setAttribute('x2', x);
  }

  function point(event) {
    const box = plot.getBoundingClientRect();
    const { left, right } = margins(plot);
    const share = (event.clientX - box.left - left) / (box.width - left - right);
    moveTo(Math.ceil(share * DAYS));
  }
  plot.addEventListener('pointerdown', point);
  plot.addEventListener('pointermove', point);
  plot.addEventListener('keydown', (event) => {
    const moves = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1, PageDown: -10, PageUp: 10, Home: -DAYS, End: DAYS };
    if (!(event.key in moves)) return;
    event.preventDefault();
    moveTo(day + moves[event.key]);
  });
  plot.addEventListener('focus', () => moveTo(day));

  new ResizeObserver(() => {
    if (!plot.clientWidth) return; // the result has left the page
    const reading = plot.classList.contains('reading');
    render(plot, sellers);
    moveTo(day, reading);
  }).observe(plot);
  render(plot, sellers);
  moveTo(day, false);

  for (let tenth = 10; tenth <= DAYS; tenth += 10) {
    const row = figure.querySelector('tbody').insertRow();
    const header = document.createElement('th');
    header.scope = 'row';
    header.textContent = tenth;
    row.append(header);
    for (const { season } of sellers) {
      const price = priceText(season, tenth);
      row.insertCell().textContent = price === 'sold out' ? 'Sold out' : price;
    }
  }
}
