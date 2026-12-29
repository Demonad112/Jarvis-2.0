"""JARVIS is one person, on the computer and on the server."""

import re
from pathlib import Path

import main

PROMPT = Path(main.PROMPT_PATH).read_text(encoding="utf-8")


def test_the_prompt_is_there_and_has_what_is_filled_in():
    assert main._load_system_prompt() == PROMPT
    names = set(re.findall(r"\{([a-z]+(?:_[a-z]+)*)\}", PROMPT)) - {"braces"}
    assert names == {"assistant_name", "platform", "capabilities", "limits"}


def test_the_character_does_not_weaken_a_confirmation():
    voice = " ".join(PROMPT.split("[VOICE]\n")[1].split("\n[")[0].split())
    assert "needs their confirmation still needs it" in voice
    assert "Do not recite lines from films" in voice
    assert "[UNTRUSTED CONTENT]" in PROMPT and "[CONFIRMATION_PENDING]" in PROMPT
