import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client() -> TestClient:
    # No context manager: skips the lifespan (worker threads, Neo4j connect).
    return TestClient(app)


def test_root_serves_workspace_chat_and_queue_moves(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "<title>AutoCAB — Tổng quan</title>" in response.text
    assert "/static/dashboard/chat.js" in response.text
    queue = client.get("/queue")
    assert queue.status_code == 200 and "/static/dashboard/dashboard.js" in queue.text and 'data-nav="queue"' in queue.text
    assert 'id="cy"' not in response.text
    assert 'data-nav="overview"' in response.text
    assert "/static/shared/nav.js" in response.text


def test_topology_serves_graph_viewer(client: TestClient) -> None:
    response = client.get("/topology")
    assert response.status_code == 200
    assert 'id="cy"' in response.text
    assert "tab-btn-hyperscale" not in response.text
    assert 'data-nav="topology"' in response.text


def test_legacy_dcim_routes_redirect_to_dashboard(client: TestClient) -> None:
    for path in ("/monitoring", "/dcim"):
        response = client.get(path, follow_redirects=False)
        assert response.status_code == 301
        assert response.headers["location"] == "/"


def test_dashboard_assets_are_served(client: TestClient) -> None:
    for path in ("/static/dashboard/dashboard.js", "/static/dashboard/dashboard.css"):
        assert client.get(path).status_code == 200


def test_cab_studio_nav_points_to_new_routes(client: TestClient) -> None:
    html = client.get("/cab/").text
    assert 'href="/cab/impact-map.html"' in html          # the impact map replaced the topology lab link
    assert 'href="/monitoring"' not in html
    assert client.get("/cab/impact-map.html").status_code == 200


def test_cab_studio_rail_order_is_overview_cr_impact_map(client: TestClient) -> None:
    html = client.get("/cab/").text
    assert html.index("Tổng quan") < html.index("Quản lý CR") < html.index(">Bản đồ tác động<")


def test_shared_nav_assets_are_served(client: TestClient) -> None:
    for path in ("/static/shared/nav.js", "/static/shared/nav.css"):
        assert client.get(path).status_code == 200


def test_overview_endpoint_is_registered(client: TestClient) -> None:
    paths = {route.path for route in app.routes}
    assert "/api/overview" in paths


def test_cab_studio_has_bo_decision_flow(client: TestClient) -> None:
    html = client.get("/cab/").text
    assert 'id="approve-cr"' in html and 'id="return-cr"' in html and 'id="return-dialog"' in html
    js = client.get("/cab/return-ui.js")
    assert js.status_code == 200
    # Decision is persisted through the review API with explicit reason codes.
    assert "/review" in js.text and "reason_codes" in js.text
    assert "'APPROVED'" in js.text and "'REJECTED'" in js.text


def test_cab_import_dialog_is_folder_based(client: TestClient) -> None:
    html = client.get("/cab/").text
    assert 'id="import-folder"' in html and "webkitdirectory" in html
    assert 'accept=".xlsx"' not in html  # the single-MOP upload form is gone
    assert client.get("/cab/import-ui.js").status_code == 200
