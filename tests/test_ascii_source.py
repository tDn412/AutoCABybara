"""Guards for the GD1 text split: app/**/*.py stays ASCII, and every key the
code asks app.text for exists in the data files (so a typo fails here, not in
production)."""
from __future__ import annotations

import ast
import re
from pathlib import Path

from app.text import all_message_keys, all_parser_term_keys, all_prompt_names

APP = Path(__file__).resolve().parents[1] / "app"

# Not converted yet: files with uncommitted work by another author (kept out of
# the text split to avoid conflicts). Remove entries as they are converted.
ASCII_ALLOWLIST = {
    "llm/gateway.py",
    "connectors/embedding.py",
    "connectors/rerank.py",
    "knowledge/index.py",
}


def _py_files():
    return sorted(p for p in APP.rglob("*.py") if "__pycache__" not in p.parts)


def test_app_python_sources_are_ascii():
    bad = []
    for path in _py_files():
        rel = path.relative_to(APP).as_posix()
        if rel in ASCII_ALLOWLIST:
            continue
        text = path.read_text(encoding="utf-8")
        if not text.isascii():
            line = next(i for i, ln in enumerate(text.splitlines(), 1) if not ln.isascii())
            bad.append(f"{rel}:{line}")
    assert not bad, "non-ASCII characters in: " + ", ".join(bad)


def _used_keys():
    used = {"msg": {}, "term": {}, "terms": {}, "prompt": {}}
    for path in _py_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            fn = node.func
            name = fn.id if isinstance(fn, ast.Name) else fn.attr if isinstance(fn, ast.Attribute) else None
            if name not in used:
                continue
            arg = node.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                used[name].setdefault(arg.value, f"{path.relative_to(APP).as_posix()}:{node.lineno}")
    return used


def test_every_referenced_key_exists():
    used = _used_keys()
    missing = []
    missing += [f"msg {k} ({w})" for k, w in used["msg"].items() if k not in all_message_keys()]
    parser_keys = all_parser_term_keys()
    for kind in ("term", "terms"):
        missing += [f"{kind} {k} ({w})" for k, w in used[kind].items() if k not in parser_keys]
    missing += [f"prompt {k} ({w})" for k, w in used["prompt"].items() if k not in all_prompt_names()]
    assert not missing, "keys missing from app/text: " + "; ".join(missing)


def test_message_placeholders_match_call_kwargs():
    """For literal-key msg() calls without **kwargs, every {placeholder} in the template is supplied."""
    from app.text import _messages

    templates = _messages()
    problems = []
    for path in _py_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and isinstance(node.func, (ast.Name, ast.Attribute)) and node.args):
                continue
            fn = node.func
            if (fn.id if isinstance(fn, ast.Name) else fn.attr) != "msg":
                continue
            arg = node.args[0]
            if not (isinstance(arg, ast.Constant) and arg.value in templates):
                continue
            if any(k.arg is None for k in node.keywords):
                continue
            given = {k.arg for k in node.keywords}
            needed = {m.split(".")[0].split("[")[0].split("!")[0].split(":")[0]
                      for m in re.findall(r"(?<!\{)\{([^{}]*)\}", templates[arg.value])}
            if needed - given:
                problems.append(f"{arg.value} ({path.relative_to(APP).as_posix()}:{node.lineno}) lacks {sorted(needed - given)}")
    assert not problems, "; ".join(problems)


def test_message_templates_parse_as_format_strings():
    """A stray brace in a template would only blow up when the message is rendered; catch it here."""
    import string

    from app.text import _messages

    bad = []
    for key, template in _messages().items():
        try:
            list(string.Formatter().parse(template))
        except ValueError as error:
            bad.append(f"{key}: {error}")
    assert not bad, "; ".join(bad)
