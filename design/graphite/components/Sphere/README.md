A shell of 162 nodes with a finer shell and a core of light inside. It is the face of JARVIS, and each state has its own shape as well as its own colour.

| State | Shape | Colour |
|---|---|---|
| `listening` | Gold core, three orbits with a satellite each, a little dust | `warm` in `wire` |
| `thinking` | Slightly smaller, ice core, three runners on a ring, faster turn | `pri` |
| `speaking` | White shell, larger core, 72 ticks round the ring that follow the voice | `white` and `warm` |
| `muted` | Smaller and faint, no core, dashed ring and a bar across | `muted-c` |

- Always put the state in words beside it: a `StatusChip` or text.
- You provide `size`, `state` and `level`. It leans towards the pointer.
- Never recolour it, put a second one on the screen, or use it as a loading spinner. For waiting inside a panel use `Spinner`.
- Glow is drawn as soft radial spots, not as a blur, so it can be painted from small prepared pictures in Qt.
