"""`jarvis dev`: the compact window with the Development preset, for this folder.

The window itself finds out whether it runs already and switches the preset on;
see desktop/crates/app/src/dev.rs. Here only the folder is found and handed over.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def _terminal_folder(handed: str | None, root: Path, frozen: bool) -> str:
    """Where `jarvis dev` was typed, or "" when nobody knows."""
    if handed is not None:
        return handed if Path(handed).is_dir() else ""
    here = Path.cwd()
    # An older launcher went to the program's folder and told nobody.
    if frozen and here.resolve() == root.resolve():
        return ""
    return str(here)


def run_dev(handed: str | None) -> int:
    from cli.command_install import renew_cli_command
    from core.runtime_paths import PATHS
    from core.system import window_program

    frozen = bool(getattr(sys, "frozen", False))
    program = window_program.find(PATHS.app_root)
    if program is None:
        print(
            "The compact window has not been built in this copy of JARVIS yet. Build it once:\n"
            "  cargo build --release --manifest-path desktop/Cargo.toml -p jarvis-desktop"
        )
        return 1
    folder = _terminal_folder(handed, PATHS.app_root, frozen)
    # An installed JARVIS renews its launcher at every start (main.py).
    if handed is None and not frozen and renew_cli_command(PATHS.app_root):
        folder = ""
        print(
            "The jarvis command was renewed, because the old one did not tell where "
            "it was typed. Type `jarvis dev` once more to open this folder's project."
        )
    try:
        subprocess.Popen(
            [str(program), "dev", folder],
            cwd=str(program.parent),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
        )
    except OSError as exc:
        print(f"The compact window could not be started: {exc}")
        return 1
    return 0
