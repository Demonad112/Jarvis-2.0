"""Secrets inside config/api_keys.json: one way in, one way out.

The Gemini key is stored through core/secretstore (DPAPI on Windows, a key kept
by the operating system elsewhere). So are the keys of the other models and the
passwords and tokens of plugins, which stand deeper: see `provider_keys` and
`plugin_secrets`. The file keeps its name, its layout and every other value;
only the stored text of a key changes.

    seal(name, value)      the text to store
    open_value(name, raw)  the usable value, "" when it cannot be opened here
    revealed(config)       a copy of a config dict with its secrets opened

Never write the result of ``revealed`` back to the file: that would put the
plain key on disk again.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator

from core import secretstore

GEMINI_KEY = "gemini_api_key"
PROTECTED_KEYS = (GEMINI_KEY,)
_ENTROPY = "config:{}"
_warned: set[str] = set()


def _name(key: str) -> str:
    return _ENTROPY.format(key)


def is_sealed(value: object) -> bool:
    return isinstance(value, str) and secretstore.is_protected(value)


def seal(key: str, value: str) -> str:
    """Protect ``value`` and prove it opens again before anyone stores it.

    Raises secretstore.SecretStoreError when protection exists but fails, so a
    secret is never quietly downgraded. A system with no key store at all (a
    Linux desktop whose keyring stays locked) stores the value as it did
    before, and says so.
    """
    if not value or is_sealed(value):
        return value
    if not secretstore.available():
        if key not in _warned:
            _warned.add(key)
            print(
                f"[Config] WARNING: this system offers no secret storage; {key} is "
                "kept in the settings file unprotected."
            )
        return value
    sealed = secretstore.protect(value, _name(key))
    if secretstore.reveal(sealed, _name(key), cache=False) != value:
        raise secretstore.SecretStoreError("Protected value could not be read back")
    return sealed


def open_value(key: str, stored: object) -> str:
    """The usable value. A plain value from an older version is accepted."""
    if not isinstance(stored, str) or not stored:
        return ""
    return secretstore.reveal(stored, _name(key)) or ""


def revealed(config: dict) -> dict:
    """``config`` with secrets opened, for reading only."""
    result = dict(config)
    for key in PROTECTED_KEYS:
        if is_sealed(result.get(key)):
            result[key] = open_value(key, result[key])
    block = result.get(PLUGINS)
    if isinstance(block, dict):
        # Everything sealed is opened, whatever the rules below say today: a
        # plugin that is gone or renamed its field must not lose its token.
        result[PLUGINS] = {
            space: {
                field: open_value(plugin_name(space, field), value)
                if is_sealed(value)
                else value
                for field, value in values.items()
            }
            if isinstance(values, dict)
            else values
            for space, values in block.items()
        }
    return result


# ── the keys of other models: providers.creds*.<provider>.api_key ────────────

PROVIDER_FIELD = "api_key"


def provider_keys(config: dict) -> Iterator[tuple[dict, str, tuple[str, str]]]:
    """Each stored key as (its place, the name it is sealed under, where it is)."""
    block = config.get("providers")
    for part, creds in block.items() if isinstance(block, dict) else ():
        if not part.startswith("creds") or not isinstance(creds, dict):
            continue
        for provider, values in creds.items():
            if isinstance(values, dict) and isinstance(values.get(PROVIDER_FIELD), str):
                if values[PROVIDER_FIELD]:
                    yield values, provider_name(provider), (part, provider)


def provider_name(provider: str) -> str:
    return f"providers.{provider}.{PROVIDER_FIELD}"


# ── what plugins keep: plugin_config.<namespace>.<field> ─────────────────────

PLUGINS = "plugin_config"
# A field is a secret by its name, or because its plugin draws it as a password.
_SECRET_FIELD = re.compile(
    r"(^|_)(token|secret|password|passphrase|passcode|(access|pair(ing)?)_code"
    r"|(api|vault|private)_?key)$",
    re.IGNORECASE,
)
_declared: set[tuple[str, str]] = set()


def declare(namespace: str, fields: Iterable[object]) -> None:
    """Remember the password fields of a plugin's PLUGIN_SETTINGS."""
    for field in fields:
        if isinstance(field, dict) and field.get("type") == "password":
            _declared.add((str(namespace), str(field.get("key"))))


def is_secret_field(namespace: str, field: str) -> bool:
    return (namespace, field) in _declared or bool(_SECRET_FIELD.search(field))


def plugin_secrets(config: dict) -> Iterator[tuple[dict, str, str, tuple[str, str]]]:
    """Each stored secret as (its place, its field, the name it is sealed under,
    where it is). Values that are not text are left alone."""
    block = config.get(PLUGINS)
    for space, values in block.items() if isinstance(block, dict) else ():
        for field, value in values.items() if isinstance(values, dict) else ():
            if not isinstance(value, str) or not value:
                continue
            if is_sealed(value) or is_secret_field(space, field):
                yield values, field, plugin_name(space, field), (space, field)


def plugin_name(namespace: str, field: str) -> str:
    return f"plugins.{namespace}.{field}"
