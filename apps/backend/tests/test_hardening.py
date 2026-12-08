"""T23 — What a production deployment must not expose."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_app


@pytest.mark.parametrize(("environment", "status"), [("development", 200), ("production", 404)])
def test_the_api_documentation_is_private_in_production(
    monkeypatch: pytest.MonkeyPatch, environment: str, status: int
) -> None:
    monkeypatch.setattr(get_settings(), "environment", environment)
    client = TestClient(create_app())

    assert [client.get(path).status_code for path in ("/docs", "/openapi.json")] == [status] * 2


def test_api_answers_carry_the_security_headers() -> None:
    headers = TestClient(create_app()).get("/health").headers

    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"
    assert headers["content-security-policy"] == "frame-ancestors 'none'"
