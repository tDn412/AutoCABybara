"""Static contracts for the dependency-free AutoCAB frontend."""

from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
import re


STATIC_DIR = Path(__file__).parents[1] / "app" / "static"


class _IdCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: list[str] = []

    def handle_starttag(self, _tag: str, attrs: list[tuple[str, str | None]]) -> None:
        element_id = dict(attrs).get("id")
        if element_id:
            self.ids.append(element_id)


def _frontend_sources() -> tuple[str, str]:
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    javascript = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    return html, javascript


def test_frontend_ids_are_unique_and_javascript_targets_exist() -> None:
    html, javascript = _frontend_sources()
    parser = _IdCollector()
    parser.feed(html)

    counts = Counter(parser.ids)
    assert [element_id for element_id, count in counts.items() if count > 1] == []

    selector_ids = set(re.findall(r'''\$\(["']#([^"']+)["']\)''', javascript))
    selector_ids.update(
        re.findall(r'''getElementById\(["']([^"']+)["']\)''', javascript)
    )
    assert sorted(selector_ids - set(parser.ids)) == []


def test_frontend_has_no_known_stale_loader_reference() -> None:
    _, javascript = _frontend_sources()
    assert "loadData()" not in javascript
    assert "loadMaster" not in javascript
    assert "/api/graph/seed" not in javascript  # destructive seed is not exposed to operators


def test_primary_navigation_exposes_accessible_tabs() -> None:
    html, _ = _frontend_sources()
    assert 'role="tablist"' in html
    assert html.count('role="tab"') == 4
    assert 'aria-label="Trạng thái CR"' in html
    assert 'class="skip-link"' in html
    assert 'class="primary-workflow"' in html
    assert 'class="tools-disclosure"' in html


def test_secondary_intake_options_use_progressive_disclosure() -> None:
    html, javascript = _frontend_sources()
    assert 'class="ingest-presets-box optional-panel"' in html
    assert '<div class="folder-intake-actions" hidden>' in html
    assert 'actions.hidden = files.length === 0' in javascript
