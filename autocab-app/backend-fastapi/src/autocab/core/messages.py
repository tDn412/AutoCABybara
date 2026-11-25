"""Vietnamese strings for people, loaded from messages.vi.toml packaged next to this file."""

import tomllib
from functools import cache
from importlib.resources import files


@cache
def _messages() -> dict[str, dict[str, str]]:
    raw = (files("autocab.core") / "messages.vi.toml").read_text(encoding="utf-8")
    return tomllib.loads(raw)


def problem_title(slug: str) -> str:
    """Title of problem ``slug``; the slug itself when the file has no entry for it."""
    return _messages().get("problems", {}).get(slug, slug)


def all_messages() -> dict[str, dict[str, str]]:
    """Every section, for tests that check each slug used in code has a title."""
    return _messages()
