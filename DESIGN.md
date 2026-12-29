# Design of the web game

The page is in `web/`. A stranger opens it, understands it in 10 seconds, plays a season in under a minute, and sees whether they earned more than the engine.

## Idea: an airport sign

The game is about seats and a departure day, so the page looks like airport signs: a yellow board, black type, square shapes, and numbered gates. Signs are made to be understood at a glance by people who are in a hurry, and that is also this page's job.

- The game sits on one large yellow board. Everything else is black on white.
- The three seasons are three black squares with a yellow number, like gate numbers.
- No gradients, shadows, glass effects, photos, emoji, or rounded cards. No airline name or logo.

## Colors

| Name | Value | Use |
|---|---|---|
| Sign yellow | `#FFC72C` | The board, and text on black |
| Ink | `#111111` | Text, sold seats, main buttons |
| Paper | `#FFFFFF` | Page and result background |
| Soft ink | `#4A4A4A` | Secondary text on paper only. On yellow, use ink |
| Rule | `#D9D9D9` | Hairlines and grid lines on paper |
| Ink, hover and pressed | `#333333`, `#000000` | Main buttons only |
| You | `#C2410C` | The player's price line and its key |
| Engine | `#1D5FD1` | The engine's price line and its key |

`You` and `Engine` are for marks in the chart and the small keys next to names. Text stays ink. The pair passes checks for color blindness and for contrast on white. Never use color alone: every line and row also has its name.

## Type

`"Helvetica Neue", Helvetica, Arial, sans-serif` everywhere. Airport signs use this kind of typeface, and it needs no download. Use bold for numbers and headings, regular for the rest. Numbers that change use `font-variant-numeric: tabular-nums`, so that they don't jump. Use sentence case. Body text is at least 16 px.

## Shape and space

Corners have a 4 px radius at most. Lines are 2 px ink on yellow and 1 px on paper. There are two exceptions: seats on a phone have 1.5 px lines, because they are only about 13 px wide, and a 2 px ink line on paper marks a total or a new part. Spacing uses steps of 4 px, except inside small marks such as seats and season squares. Every touch target is at least 44 px high and wide. Focus shows a 3 px ink outline with a 2 px gap, on both yellow and white.

## Screens

There is one page. The board changes between three states. Below the board are two short sections and the footer. They never change, and they are hidden during a season. The player has nothing to read there then, and the text doesn't jump when the season ends.

### 1. Start

Heading, two or three short sentences, the rule about separate copies, the price control, and the start button. All of it is visible without scrolling at 360 × 640 and 1280 × 720.

### 2. During a season

The heading and introduction disappear, so that the board is at the top. The whole board fits without scrolling at 360 × 640. From top to bottom on a phone:

1. **Gates:** the word "Season", then 1, 2, and 3 with the current one marked, and "Market 17 of 60". They aren't buttons and mustn't look like the buttons below.
2. **Numbers:** day, seats left, and money.
3. **Seat map:** 80 seats in four rows of 20 with an aisle in the middle. An empty seat is an outline. A sold seat is solid ink. Seats fill from the front.
4. **Recent sales:** one small bar for each of the last 10 days, and one sentence about the pace.
5. **Price:** the price in very large type, with −5, −1, +1, and +5 buttons, and a slider from $1 to $150.
6. **Controls:** pause, and speed.

On a wide screen, the seat map and recent sales are on the left. The price and controls are on the right.

Never show the engine's price, sales, or money in this state, or say whether it's ahead.

### 3. Result

White background with a yellow band for the headline. It contains:

1. **Headline:** who earned more, and by how much.
2. **Three rows:** you, the engine, and the best single price. Each has its money and one short detail.
3. **Chart:** both price lines over 100 days. This is the only chart.
4. **Next step:** the price control and a button for the next season, as on the start screen. The control shows the last price of the season. It's often a low price to clear the last seats, so the player must be able to change it before the first day sells.

After season 3, the answer to the whole game comes first. The order is: the headline over three seasons, the table of seasons with the total, the best single price for three seasons, the button for a new market, and then season 3 with its own three rows and chart.

## Chart

- Two step lines, one color each. The engine's line is 2 px and lies on top of the player's line, which is 4 px, so that both stay visible on days with the same price. The x-axis is the day, 1 to 100. The y-axis is the price in dollars and starts at $0.
- A line ends on the day when that seller sells out, with an 8 px dot. The engine's price after that day is meaningless, so never draw it.
- Each line has its name at its end. A legend above the chart names both, because the ends can be close together. Labels never overlap each other or leave the chart.
- Moving a pointer over the chart, or pressing the arrow keys when it has focus, shows a vertical line and both prices for that day.
- Below it, a closed `details` element has a table with both prices for every tenth day.

## Motion

A season is motion by nature, because the numbers change each day. Nothing else moves, except that a seat fills in 100 ms. The bars change at once, because each day moves them to another place and an animation would show wrong heights. With `prefers-reduced-motion: reduce`, seats fill at once too.

Nothing on the page may jump by itself. The layout shift of a whole season stays under 0.1, including the change to the result.

A price button is shaded while it's pressed, and while a mouse pointer is over it. On a touchscreen, the shade ends with the tap.

## Accessibility

- Text can grow to 200% without being cut off. Boxes with text grow with it. The chart keeps its height, and the table below it has the same prices.
- After the screen changes, the board ignores touch and mouse for 0.4 seconds, so that a double-tap can't press a button or move the slider on the next screen. The keyboard always works.
- The list of recent sales tells a screen reader that the newest day is last.
- Everything works with a mouse, touch, or only a keyboard. The slider is a real `input type="range"`, and the buttons are real buttons.
- When a season starts, focus moves to the price slider. When it ends, focus moves to the result headline.
- A polite live region announces every 20th day, a sell-out, and the result. It doesn't announce every day. It also announces the new price after a press on one of the four price buttons.
- Text contrast is at least 4.5 to 1. Borders of controls are at least 3 to 1.

## Text

Use this text. Values in capitals are filled in.

**Start**

- Heading: "Can you price better than the engine?"
- "Sell 80 seats in 100 days. Whoever earns more money wins."
- "The days run by themselves, about 35 seconds in total. Move the price at any time. A high price sells slowly, and a low price sells out early. Empty seats earn nothing."
- "Nobody tells you what customers will pay. The engine doesn't know either. You both face the same customers, in separate copies of the market, so you don't take customers from each other."
- Button: "Start season 1"

**During a season**

- Labels: "Season" before the three squares, "Day", "Seats left", "Money", "Your price", "Seats sold per day, last 10 days".
- The day has a small "of 100" after its number.
- Pace, if the seats would last: "At this pace, SEATS seats stay empty."
- Pace, if they wouldn't: "At this pace, you sell out on day DAY."
- Pace, before day 5: "Watch the first days, then change the price."
- Buttons: "Pause" and "Resume", "Speed 1×" and "Speed 3×".

**Result of a season**

- Headline: "You earned $AMOUNT more than the engine in season N." or "The engine earned $AMOUNT more than you in season N." or "You and the engine earned the same in season N."
- Row details: "SEATS seats sold", followed by ", sold out on day DAY" if that happened.
- Best single price: "$PRICE all season. For comparison only, because nobody could know it before the season."
- Hint above the chart: "Touch or point at the chart to read a day."
- Next: "The next season has new customers of the same kind. You can now use the engine's prices as a hint. It never sees yours. Set your first price, then start." Then the price control, and the button "Start season N"

**Result after season 3**

- Headline: "You earned $AMOUNT more than the engine over three seasons." and the same variants.
- A table with a row per season and a total, and columns for you and the engine.
- Best single price: "$PRICE in all three seasons. For comparison only, because nobody could know it in advance."
- Button: "Play a new market"
- Heading above the last season: "Season 3"

**How the engine works**

1. "Remember. It writes down each day's price and sales, until only a few seats are left."
2. "Guess. From those sales, it estimates how many seats would sell at each price from $1 to $150. It updates the estimate every day in season 1, and later once per season. From season 2 on, it also varies the estimate a little at random, so that it keeps learning."
3. "Choose. Every day, it sets the price that would earn the most until day 100, according to its estimate and the seats it has left."

**What this shows, and what it doesn't**

- "The customers are simulated. A program decides how many come each day and what each one would pay. Neither you nor the engine sees those numbers."
- "Beating the engine, or losing to it, doesn't prove anything about profit in a real market."
- "The engine is a Python program. It played these 60 markets before you, and this page replays its prices. The markets come from one random seed, in order, and none were left out."

**Footer**

A hairline above it, then one line of text: "Made by Chawin Chaisongkram", followed by three links: "chawinkn.com", "GitHub", and "LinkedIn". They go to `https://chawinkn.com/`, `https://github.com/chawinkn`, and `https://www.linkedin.com/in/chawinkn`. Links are ink, underlined, and at least 44 px high.

**Link preview**

- Title: "Can you price better than the engine?"
- Description: "Sell 80 seats in 100 days, against a pricing engine that doesn't know the customers either. A browser game with simulated customers."
- Image: `preview.png`, 1200 × 630 px, at most 200 KB. It's a picture of the real game: the question from the start screen as one line at the top, and below it the board in the middle of a season that was really played. The whole image is sign yellow. It must be readable when it's 400 px wide, so nothing important is small. It shows no result and nothing about the engine's money or prices.
- Description of the image: "The game board during a season: a map of 80 seats, the seats left, the money, and the price control."
