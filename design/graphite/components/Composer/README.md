Where the person types to JARVIS: microphone, one line, add, lecture recording and send, in a `radius-field` frame.

- You provide `onSend`, `onMute`, `onAdd` (open a `Menu`), `onRecord`, and optionally `goal` and `screenshot`, each shown above it with its way to remove it.
- `busy` turns send into a red stop while JARVIS thinks or speaks: `onStop` interrupts him. `muted` crosses the microphone out.
- Enter sends. It sits at the bottom of the chat, under `ControlMode`.
