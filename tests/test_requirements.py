"""requirements.txt is what setup, CI and the installer use; pyproject.toml is
what pip and uv read. A package in only one of them is missing for somebody:
`mcp` was, and no MCP app could connect in an installed JARVIS."""

import re
import tomllib
from pathlib import Path

import pytest
from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parents[1]


def _known(lines):
    """{package: [requirement, ...]}; one package may stand once per system."""
    found = {}
    for line in lines:
        line = re.sub(r"\s+#.*|^#.*", "", line).strip()
        if line:
            requirement = Requirement(line)
            name = re.sub(r"[-_.]+", "-", requirement.name).lower()
            found.setdefault(name, []).append(requirement)
    return found


TEXT = _known((ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines())
PROJECT = _known(
    tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "dependencies"
    ]
)


def test_both_lists_name_the_same_packages():
    assert sorted(TEXT) == sorted(PROJECT)


@pytest.mark.parametrize("name", sorted(TEXT.keys() & PROJECT.keys()))
def test_both_lists_ask_for_a_package_on_the_same_systems(name):
    markers = [
        sorted(str(one.marker or "") for one in group[name])
        for group in (TEXT, PROJECT)
    ]
    assert markers[0] == markers[1]


@pytest.mark.parametrize("module", ["mcp", "PIL", "cryptography", "pypdf"])
def test_what_the_core_imports_late_is_installed(module):
    """Imported inside a function, so nothing else notices when it is gone."""
    pytest.importorskip("numpy")  # a bare checkout without the requirements
    __import__(module)
