The top bar, floating on the ground: window buttons, name and version, the connection on the left; what is going on in the middle; clock, network, microphone and two buttons on the right. 54px high.

- You provide `version`, `online` with `connection` (the real provider: LOCAL LLM, GEMINI LIVE), `caption`, `time`, `network`, `mic` (the real device) and up to three `IconButton`s as children.
- `caption` is one true line in capitals: the session, or the goal. Below 1180px it goes.
- Panel switches, full screen, console, terminal and showcase live in the menu of the `view` button, not in the bar.
- `controls` are the three window buttons: close, minimize, maximize. They have names and a 19 by 28px hit area. Leave them out where the system draws its own frame.
