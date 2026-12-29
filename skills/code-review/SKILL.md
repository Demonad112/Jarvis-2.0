---
name: "Code review"
description: "Use when the user wants a code review, diff check, bug hunt, or quality audit of local files or a git repository."
---

1. Inspect the target first: use github_sentinel for local git status or repo context, and file_controller to read the changed or named files. Do not guess code you have not read.
2. Check for real defects in order of severity: security or data-loss risks, logic bugs and edge cases, missing timeouts or error handling, and clarity or maintainability issues.
3. Group findings into Critical, Warning, and Nitpick, citing the exact file path and symbol or line for each issue.
4. Keep every fix suggestion concrete and minimal; skip style nitpicks if there are higher-severity bugs.
5. Do not edit files or run tests until the user asks; if they ask to apply fixes, make targeted changes through file_controller or code_helper so each write is approved and undoable.
