"""Security tests for LocalSecurityMiddleware (Spec 006 — US4)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from standup_ai.ingestion.paths import SessionSourcePaths
from standup_ai.providers.credentials import InMemoryCredentialStore
from standup_ai.web.app import create_app
from standup_ai.web.security import TOKEN_HEADER, generate_launch_token
from standup_ai.web.service import StandupWebService


def _make_client(tmp_path: Path, *, port: int = 8765, token: str | None = None):
    launch_token = token or generate_launch_token()
    service = StandupWebService(
        config_dir=tmp_path / "cfg",
        paths=SessionSourcePaths(
            claude_projects_dir=tmp_path / "claude",
            copilot_home_dir=tmp_path / "copilot",
        ),
        credential_store=InMemoryCredentialStore(),
    )
    app = create_app(port=port, launch_token=launch_token, service=service)
    client = TestClient(app, base_url=f"http://127.0.0.1:{port}")
    return client, launch_token


def test_api_rejects_missing_and_invalid_launch_token(tmp_path: Path) -> None:
    client, valid_token = _make_client(tmp_path)

    resp_missing = client.get("/api/settings")
    assert resp_missing.status_code == 401
    assert "access-control-allow-origin" not in resp_missing.headers

    resp_wrong = client.get("/api/settings", headers={TOKEN_HEADER: "wrong-token"})
    assert resp_wrong.status_code == 401

    resp_ok = client.get("/api/settings", headers={TOKEN_HEADER: valid_token})
    assert resp_ok.status_code == 200
    assert "access-control-allow-origin" not in resp_ok.headers
    assert resp_ok.headers.get("x-frame-options") == "DENY"
    assert resp_ok.headers.get("cache-control") == "no-store"


def test_relaunch_rotates_token_and_rejects_previous_token(tmp_path: Path) -> None:
    _, first_token = _make_client(tmp_path, port=8765)
    client2, second_token = _make_client(tmp_path, port=8765)
    assert first_token != second_token

    assert client2.get("/api/settings", headers={TOKEN_HEADER: first_token}).status_code == 401
    assert client2.get("/api/settings", headers={TOKEN_HEADER: second_token}).status_code == 200


def test_host_header_validation_blocks_dns_rebinding(tmp_path: Path) -> None:
    client, token = _make_client(tmp_path, port=8765)

    for bad_host in ("evil.example:8765", "127.0.0.1:9999", "0.0.0.0:8765", "evil.local"):
        resp_root = client.get("/", headers={"Host": bad_host})
        assert resp_root.status_code == 403
        assert "access-control-allow-origin" not in resp_root.headers

        resp_api = client.get(
            "/api/settings",
            headers={"Host": bad_host, TOKEN_HEADER: token},
        )
        assert resp_api.status_code == 403

    # localhost with matching port is permitted
    resp_localhost = client.get(
        "/api/settings",
        headers={"Host": "localhost:8765", TOKEN_HEADER: token},
    )
    assert resp_localhost.status_code == 200


def test_origin_referer_and_cors_preflight_rejected(tmp_path: Path) -> None:
    client, token = _make_client(tmp_path, port=8765)

    # Foreign Origin rejected on GET and POST
    for foreign_origin in ("https://evil.example", "http://127.0.0.1:9999", "null"):
        resp = client.get(
            "/api/settings",
            headers={"Origin": foreign_origin, TOKEN_HEADER: token},
        )
        assert resp.status_code == 403
        assert "access-control-allow-origin" not in resp.headers

    # OPTIONS preflight rejected with no permissive CORS headers
    preflight = client.options(
        "/api/preview",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert preflight.status_code == 403
    assert "access-control-allow-origin" not in preflight.headers

    # Foreign Referer on mutating POST without Origin rejected
    bad_referer = client.post(
        "/api/preview",
        json={"window_mode": "last_24h"},
        headers={"Referer": "https://evil.example/attack", TOKEN_HEADER: token},
    )
    assert bad_referer.status_code == 403

    # Same-origin Origin header is allowed, still no permissive CORS header emitted
    same_origin = client.post(
        "/api/preview",
        json={"window_mode": "last_24h"},
        headers={"Origin": "http://127.0.0.1:8765", TOKEN_HEADER: token},
    )
    assert same_origin.status_code == 200
    assert "access-control-allow-origin" not in same_origin.headers
