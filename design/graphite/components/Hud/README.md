The centrepiece: the sphere between two graduated arcs, the name, the state chip, the sound bars and one line that says what to do.

- One per window, in the middle, taking all the room the side panels leave. It has no card: put it straight on the ground (`jv-ground`). At least 300 by 300px.
- You provide `state` (`listening`, `thinking`, `speaking`, `muted`), `level` (0 to 1, or a function of time) and `onToggleMute`, which a double click calls. Give the person a visible microphone button too.
- `name` is the assistant's name. `hint` replaces the line at the bottom.
- With Reduce Motion it is a still picture, so state must be readable from shape and chip.
