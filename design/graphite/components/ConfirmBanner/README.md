The question before an action that cannot be taken back. It floats over the centrepiece with an `acc` outline and says exactly what will happen.

- Always written by the program from the real action, as plain text. Never by the model alone.
- Cancel has the focus. Confirm works after 0.6 seconds, so a click meant for something else answers nothing.
- `trust` adds the longer permission, and says what it covers.
- You provide `title` as a question, `detail`, `onAnswer(yes)`.

Written from `ConfirmBanner` in `gui/app/main_window.py`.
