"""Loader for externalized Vietnamese text, LLM prompts, and parser terms.

AGENTS.md (GUIDE_REFACTOR starter, section 5) requires app/**/*.py to stay
ASCII-only; user-facing Vietnamese text lives in data files instead. This
module is the single place that reads those data files from disk, caches
them at module level (loaded once per process, treated as read-only after
that), and exposes small lookup helpers:

  - ``msg(key, **kwargs)``   -- user-facing strings: conclusions, rule
    messages/evidence, step labels, brief headings. Backed by
    ``messages.vi.toml``. Placeholders use ``str.format`` field syntax
    (``{name}``, ``{amount:.1f}``, ``{obj.attr}``) -- same mechanism an
    f-string used, just supplied explicitly instead of from local scope.
  - ``term(key)`` / ``terms(key)`` -- parser keywords, column-name aliases,
    and regex pattern sources (as literal strings, so backslashes are not
    escape sequences). Backed by ``parser_terms.vi.toml``.
  - ``prompt(name)`` -- raw LLM prompt text, byte-for-byte, from
    ``prompts/<name>.md``. No stripping: leading/trailing whitespace in the
    file is part of the prompt.

All three raise ``KeyError``/``FileNotFoundError`` immediately (at call time,
not at import time, since callers may precompile regex from ``term()`` at
module scope) when a key/file is missing, so a typo fails loudly instead of
silently returning empty text.
"""
from __future__ import annotations

import tomllib
from functools import lru_cache
from pathlib import Path
from typing import Any

_DIR = Path(__file__).resolve().parent
_PROMPTS_DIR = _DIR / "prompts"
_MESSAGES_PATH = _DIR / "messages.vi.toml"
_PARSER_TERMS_PATH = _DIR / "parser_terms.vi.toml"


@lru_cache(maxsize=1)
def _messages() -> dict[str, str]:
    with open(_MESSAGES_PATH, "rb") as f:
        return tomllib.load(f)


@lru_cache(maxsize=1)
def _parser_terms() -> dict[str, Any]:
    with open(_PARSER_TERMS_PATH, "rb") as f:
        return tomllib.load(f)


@lru_cache(maxsize=None)
def _prompt_text(name: str) -> str:
    path = _PROMPTS_DIR / f"{name}.md"
    return path.read_text(encoding="utf-8")


def msg(key: str, **kwargs: Any) -> str:
    """Return the Vietnamese message stored under `key`, formatted with `kwargs`."""
    try:
        template = _messages()[key]
    except KeyError as exc:
        raise KeyError(f"unknown message key: {key!r}") from exc
    return template.format(**kwargs) if kwargs else template


def term(key: str) -> str:
    """Return a single parser keyword/regex-source string stored under `key`."""
    try:
        value = _parser_terms()[key]
    except KeyError as exc:
        raise KeyError(f"unknown parser term key: {key!r}") from exc
    if not isinstance(value, str):
        raise TypeError(f"parser term {key!r} is not a string: {type(value)!r}")
    return value


def terms(key: str) -> list[str]:
    """Return a list of parser keywords/aliases stored under `key`."""
    try:
        value = _parser_terms()[key]
    except KeyError as exc:
        raise KeyError(f"unknown parser term key: {key!r}") from exc
    if not isinstance(value, list):
        raise TypeError(f"parser term {key!r} is not a list: {type(value)!r}")
    return value


def prompt(name: str) -> str:
    """Return the raw text of prompts/<name>.md, exactly as stored on disk."""
    return _prompt_text(name)


def all_message_keys() -> frozenset[str]:
    return frozenset(_messages())


def all_parser_term_keys() -> frozenset[str]:
    return frozenset(_parser_terms())


def all_prompt_names() -> frozenset[str]:
    return frozenset(p.stem for p in _PROMPTS_DIR.glob("*.md"))
