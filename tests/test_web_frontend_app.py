from pathlib import Path
import sys

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from web_api_helpers import authenticated_client, create_test_app


def _build_frontend_dist(tmp_path: Path) -> Path:
    dist = tmp_path / "dist"
    assets = dist / "assets"
    assets.mkdir(parents=True)
    (dist / "index.html").write_text("<html><body>frontend-shell</body></html>", encoding="utf-8")
    (assets / "app.js").write_text("console.log('frontend-asset')", encoding="utf-8")
    return dist


def test_root_serves_frontend_index(tmp_path: Path) -> None:
    client = TestClient(create_test_app(tmp_path, frontend_dist_dir=_build_frontend_dist(tmp_path)))

    response = client.get("/")

    assert response.status_code == 200
    assert "frontend-shell" in response.text


def test_static_asset_is_served_from_frontend_dist(tmp_path: Path) -> None:
    client = TestClient(create_test_app(tmp_path, frontend_dist_dir=_build_frontend_dist(tmp_path)))

    response = client.get("/assets/app.js")

    assert response.status_code == 200
    assert "frontend-asset" in response.text


def test_spa_route_falls_back_to_index(tmp_path: Path) -> None:
    client = TestClient(create_test_app(tmp_path, frontend_dist_dir=_build_frontend_dist(tmp_path)))

    response = client.get("/tasks/123")

    assert response.status_code == 200
    assert "frontend-shell" in response.text


def test_api_paths_keep_api_404_shape(tmp_path: Path) -> None:
    client = authenticated_client(create_test_app(tmp_path, frontend_dist_dir=_build_frontend_dist(tmp_path)))

    response = client.get("/api/not-found")

    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}
