The standard button, 34px high, for actions in cards, dialogs and settings.

- `primary`: the one action the screen is for. At most one in view.
- `secondary`: everything else. `ghost`: the way out.
- `danger`: removes something for good, and only after a `ConfirmBanner` or inside one's own dialog. `success`: connects or enables.
- `checked` makes it a toggle. `icon` takes a name from `Icon`.
- In panels, where room is short, use `CompactButton`; for a picture alone `IconButton`.

Written from `styled_button` in `gui/components/widgets.py`.
