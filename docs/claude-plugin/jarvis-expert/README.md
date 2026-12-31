# jarvis-expert

A Claude Code plugin that lets a new session work on [JARVIS](https://github.com/Demonad112/Jarvis-2.0) like someone who maintains it.

| Command | Does |
|---|---|
| `/jarvis-expert:jarvis [topic]` | Loads the knowledge for the topic. Also loads by itself when a request is about JARVIS |
| `/jarvis-expert:refresh` | Updates the notes after a `git pull` |

## Parts

- `references/`: ten notes on architecture, safety, features, models, both windows (with the Graphite look), the Android app, data, change recipes and decisions (with the assistant plan).
- `scripts/scan.py`: reads the facts that change often (tools, risks, messages, settings) from the code, shows what changed since the notes were written, and tells whether merging a branch publishes a release (`impact`). It only parses files and never opens settings, keys or chats. Needs Python 3.10+ and git, no packages.
- `references/stamp.json`: the commit the notes match.

## Your defaults (optional)

Copy this into `~/.claude/jarvis-expert.local.md` (all checkouts), or into `.claude/jarvis-expert.local.md` of one checkout, which wins. The second is not git-ignored here: add it to `.git/info/exclude`.

```markdown
---
app: qt
depth: brief
---
```

- `app`: `rust`, `qt` or `android`, meant when a request names none. Without it Claude asks.
- `depth`: `brief` reads one note at a time and saves tokens (the default); `full` loads the overview first.

It takes effect the next time the skill loads. Cloud sessions start on a fresh machine, so they use the defaults.

## Turn it on

**One copy only.** Choose one of these, and turn the other off: in a terminal a copy from a local folder wins over the one from the claude.ai account, so an old folder hides a new upload.

- **claude.ai account** (desktop app, web, cloud sessions, and a signed-in terminal): *Customize → Plugins → Add → Upload plugin*, with this folder as a zip.
- **Local folder**, in `.claude/settings.local.json` of the JARVIS checkout, with the path of this folder:

```json
{
  "extraKnownMarketplaces": {
    "jarvis-local": {
      "source": { "source": "directory", "path": "PATH/TO/jarvis-expert" }
    }
  },
  "enabledPlugins": { "jarvis-expert@jarvis-local": true }
}
```

Start a new session, or run `/reload-plugins`. `claude plugin list` shows which copies there are.

## Use the scan by itself

From the JARVIS folder:

```powershell
python PATH\TO\jarvis-expert\scripts\scan.py tools
python PATH\TO\jarvis-expert\scripts\scan.py --help
```
