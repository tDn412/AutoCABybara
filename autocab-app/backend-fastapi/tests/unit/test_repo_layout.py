"""Rules of the repo that tools do not check: ASCII code, problem titles, config files."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

from autocab.core.messages import all_messages
from autocab.core.problems import STATUS_SLUGS
from tests.conftest import BACKEND_DIR, CONFIG_DIR

SRC = BACKEND_DIR / "src" / "autocab"
PY_FILES = sorted([*SRC.rglob("*.py"), *(BACKEND_DIR / "tests").rglob("*.py")])


@pytest.mark.parametrize("path", PY_FILES, ids=lambda p: str(p.relative_to(BACKEND_DIR)))
def test_python_sources_are_ascii(path: Path) -> None:
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        assert line.isascii(), f"{path.name}:{number} has non-ASCII text; use messages.vi.toml"


def _slugs_in_code() -> set[str]:
    """Second argument of every Problem(status, "slug", ...) and problem_response(..., "slug")."""
    found: set[str] = set()
    for path in SRC.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "id", getattr(node.func, "attr", ""))
            index = {"Problem": 1, "problem_response": 2}.get(name)
            if index is None or len(node.args) <= index:
                continue
            arg = node.args[index]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                found.add(arg.value)
    return found


def test_every_problem_slug_has_a_title() -> None:
    titles = all_messages()["problems"]
    slugs = _slugs_in_code() | set(STATUS_SLUGS.values()) | {"internal"}
    assert {"unauthenticated", "forbidden", "not-found", "csrf"} <= slugs
    assert sorted(slugs - set(titles)) == []


def _keys(path: Path) -> list[str]:
    return [
        line.split("=", 1)[0]
        for line in path.read_text(encoding="utf-8").splitlines()
        if re.match(r"^[A-Z][A-Z0-9_]*=", line)
    ]


def test_local_example_keys_are_declared_in_example() -> None:
    example = set(_keys(CONFIG_DIR / ".env.example"))
    local = set(_keys(CONFIG_DIR / ".env.local.example"))
    assert sorted(local - example) == []


def test_secrets_in_example_are_empty() -> None:
    lines = (CONFIG_DIR / ".env.example").read_text(encoding="utf-8").splitlines()
    secrets = [lines[i + 1] for i, line in enumerate(lines[:-1]) if line.strip() == "# secret"]
    assert secrets, "no secret marked in configs/.env.example"
    for line in secrets:
        key, _, value = line.partition("=")
        assert re.fullmatch(r"[A-Z][A-Z0-9_]*", key), line
        assert value == "", f"{key} is a secret: keep its value empty in .env.example"


def test_settings_fields_are_declared_in_example() -> None:
    from autocab.core.config import Settings

    example = set(_keys(CONFIG_DIR / ".env.example"))
    assert (
        sorted(name.upper() for name in Settings.model_fields if name.upper() not in example) == []
    )


def test_migrations_are_numbered_and_forward_only() -> None:
    names = sorted(p.name for p in (SRC / "migrations").glob("*.sql"))
    assert names[:2] == ["0001_notes.sql", "0002_note_resends.sql"]
    assert all(re.fullmatch(r"\d{4}_[a-z0-9_]+\.sql", n) for n in names)
    for name in names:
        text = (SRC / "migrations" / name).read_text(encoding="utf-8").upper()
        assert "DROP TABLE" not in text, name


def test_sql_lives_only_in_repositories() -> None:
    pattern = re.compile(r"\b(SELECT|INSERT|UPDATE|DELETE)\b\s+\S+.*\b(FROM|INTO|SET|WHERE)\b")
    offenders = [
        str(p.relative_to(SRC))
        for p in SRC.rglob("*.py")
        if p.name != "repo.py" and pattern.search(p.read_text(encoding="utf-8"))
    ]
    assert offenders == []


def test_modules_with_depends_do_not_postpone_annotations() -> None:
    """Trap 20: postponed annotations hide Annotated[..., Depends(...)] from Hatchet/FastAPI."""
    future = re.compile(r"^from __future__ import annotations", re.MULTILINE)
    offenders = [
        str(p.relative_to(SRC))
        for p in SRC.rglob("*.py")
        if "Depends" in (text := p.read_text(encoding="utf-8")) and future.search(text)
    ]
    assert offenders == []
