"""What the conversation model does not get to see, and what it still does."""

import time

import pytest

from core import secret_filter
from core.secret_filter import MARKER, hide

# Put together here, so that no scanner takes them for real ones.
BODY = "abcDEF0123456789" * 3
CARD = "4111 1111 1111 1111"


@pytest.mark.parametrize(
    "secret",
    [
        "sk-" + BODY,
        "sk_" + "live_" + BODY,
        "ghp_" + BODY,
        "AIza" + BODY,
        "nvapi-" + BODY,
        "xoxb-" + BODY,
        "123456789:AA" + BODY,
        "-----BEGIN RSA PRIVATE " + f"KEY-----\n{BODY}\n-----END RSA PRIVATE KEY-----",
        CARD,
        "4111111111111111",
        "5500-0000-0000-0004",
        "3782 822463 10005",
    ],
)
def test_keys_and_cards_are_hidden_wherever_they_stand(secret):
    assert hide(f"before {secret} after") == f"before {MARKER} after"


@pytest.mark.parametrize(
    "text, code",
    [
        ("Your verification code is 482913.", "482913"),
        ("Your verification code for Google is: 482913", "482913"),
        ("Verification code\n\n482 913\n\nDo not share it", "482 913"),
        ("OTP: 5521", "5521"),
        ("482913 is your Example verification code", "482913"),
        ("G-482913 is your verification code", "482913"),
        ("Ваш код: 482913", "482913"),
        ("Код подтверждения 4829. Никому не сообщайте", "4829"),
        ("4829 — ваш код", "4829"),
        ("Tasdiqlash kodi: 48291", "48291"),
        ("Password: hunter2", "hunter2"),
        ("the password is hunter2, ok", "hunter2"),
        ('{"db_password": "correct horse"}', "correct horse"),
        ("API_KEY='a-b-c-d'", "a-b-c-d"),
        ("Пароль: qwerty12", "qwerty12"),
        ("Parol: qwerty12", "qwerty12"),
        ("PIN: 4821", "4821"),
        ("CVV 2: x, CVV: 123", "123"),
    ],
)
def test_codes_and_passwords_are_hidden(text, code):
    hidden = hide(text)
    assert code not in hidden and MARKER in hidden
    assert hide(hidden) == hidden


@pytest.mark.parametrize(
    "text",
    [
        "token = get_token()",
        "password = input('Password: ')",
        "password: str = None",
        "def login(user, password: str) -> bool:",
        'print("password: ", value, "done")',
        'password = os.environ["DB_PASSWORD"]',
        'api_key = "${API_KEY}"',
        'secret = "<your secret>"',
        "The password is wrong, try again.",
        "const int pin = 13;",
        "Order 4111111111111112 has been sent",  # the checksum is wrong
        "Order 1234567812345670 has been sent",  # nobody issues such a card
        "Time 1735387200000, id 2026122814030001",
        "Call +998 90 123 45 67 or 1-800-555-0199 on 28.12.2026 at 14:03",
        "Error code 404, postal code 100000, HTTP code: 5021",
        "The security code review of 2024 is done",
        "risk-assessment-of-the-whole-department",
        "",
    ],
)
def test_ordinary_text_and_code_stay_as_they_are(text):
    assert hide(text) == text


def test_nested_results_are_hidden_and_the_original_is_kept():
    given = {"mail": [{"text": f"card {CARD}", "size": 3}], "ok": True, "none": None}
    assert hide(given) == {
        "mail": [{"text": f"card {MARKER}", "size": 3}],
        "ok": True,
        "none": None,
    }
    assert CARD in given["mail"][0]["text"]


def test_the_person_can_switch_it_off(monkeypatch):
    monkeypatch.setattr("memory.config_manager.get_hide_secrets_enabled", lambda: False)
    assert secret_filter.for_model(CARD) == CARD


def test_settings_that_cannot_be_read_uncover_nothing(monkeypatch):
    monkeypatch.setattr("memory.config_manager.get_hide_secrets_enabled", lambda: 1 / 0)
    assert secret_filter.for_model(CARD) == MARKER


def test_the_marker_is_found_in_arguments():
    assert secret_filter.holds_marker({"edits": [{"new": f"key={MARKER}"}]})
    assert not secret_filter.holds_marker({"edits": [{"new": "key"}], "n": 1})


@pytest.mark.parametrize(
    "piece", ["a", "1", "1 ", "password ", "-----BEGIN PRIVATE KEY-----", "код ", "_-"]
)
def test_a_long_text_does_not_hold_up_the_answer(piece):
    started = time.perf_counter()
    hide(piece * (200_000 // len(piece)))
    assert time.perf_counter() - started < 5
