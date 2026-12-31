"""Which test jobs does a pull request need? Used by .github/workflows/tests.yml.

    python tools/ci_changes.py [BASE HEAD]

Prints ``job=true`` or ``job=false`` for every job. Without a base (a release, or
started by hand) every job runs.
"""

from __future__ import annotations

import re
import subprocess
import sys

_THIS = r"^\.github/workflows/tests\.yml$|^tools/ci_changes\.py$"

RULES = {
    "python": r"^(?!android/)(?!\.github/workflows/android\.yml$)"
    r".*\.(py|pyw|json|txt|toml|spec|yml|svg)$"
    r"|^(?!android/)(locales|assets|skills|config)/|^docs/plugins\.md$",
    "qt": r"^(gui|core/qt)/|^ui\.py$|^tests/test_qt|^requirements\.txt$|" + _THIS,
    # The window's program carries the icon.
    "rust": r"^(desktop|core/ipc)/|^config/jarvis\.ico$|" + _THIS,
    # Some Python tests compare the code with the documents and the window.
    "promises": r"^(docs|desktop)/|^README\.md$",
}


def jobs(files: list[str] | None) -> dict[str, bool]:
    if files is None:
        # The unit tests include what "promises" runs.
        return {name: name != "promises" for name in RULES}
    needed = {
        name: any(re.search(rule, file) for file in files)
        for name, rule in RULES.items()
    }
    needed["promises"] = needed["promises"] and not needed["python"]
    return needed


def changed(base: str, head: str) -> list[str]:
    done = subprocess.run(
        # A moved file counts at both places; -z leaves unusual names as they are.
        ["git", "diff", "--name-only", "--no-renames", "-z", base, head],
        capture_output=True,
        check=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    return [name for name in done.stdout.split("\0") if name]


def main(arguments: list[str]) -> None:
    base, head = (arguments + ["", ""])[:2]
    files = changed(base, head) if base else None
    print("\n".join(files or ["everything"]), file=sys.stderr)
    for name, needed in jobs(files).items():
        print(f"{name}={str(needed).lower()}")


if __name__ == "__main__":
    main(sys.argv[1:])
