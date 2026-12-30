A ring, 96px, for one reading, with its name and value inside and one line of detail below.

- A closed ring is a share of a whole: processor, memory. An `open` ring is a reading without a fixed end, such as network speed, or no reading at all.
- `tone="load"` runs from ice to gold (processor). Memory is `warm`, network `pri`. Above 65% it turns `acc`, above 85% `red`, whatever its own colour is. The figure is always written in the middle.
- `value={null}` shows N/A on an open grey ring: no reading is not a warning.
- For history use `TrendChart`; for plain facts `DetailRows`.
