"""Unit tests for MailwomanClient."""

from __future__ import annotations

import io
import json
import urllib.error
import urllib.request
from typing import Any

import pytest

from mailwoman_fme.client import (
    DEFAULT_BASE_URL,
    MailwomanAPIError,
    MailwomanClient,
    MailwomanTransportError,
    MailwomanValidationError,
)


class _FakeHTTPResponse:
    def __init__(self, payload: Any, status: int = 200) -> None:
        self._raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
        self.status = status

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> _FakeHTTPResponse:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        return None


def _make_recorder(response_payload: Any) -> tuple[list[dict[str, Any]], Any]:
    calls: list[dict[str, Any]] = []

    def fake_opener(request: urllib.request.Request, timeout: float) -> _FakeHTTPResponse:
        body = request.data.decode("utf-8") if request.data else None
        calls.append(
            {
                "url": request.full_url,
                "method": request.get_method(),
                "headers": {k.lower(): v for k, v in request.header_items()},
                "body": json.loads(body) if body else None,
                "timeout": timeout,
            }
        )
        return _FakeHTTPResponse(response_payload)

    return calls, fake_opener


def test_default_base_url_and_health() -> None:
    calls, opener = _make_recorder({"status": "ok", "uptime_s": 42.5})
    client = MailwomanClient(opener=opener)
    assert client.base_url == DEFAULT_BASE_URL

    result = client.health()
    assert result == {"status": "ok", "uptime_s": 42.5}
    assert calls[0]["url"] == "http://localhost:9895/health"
    assert calls[0]["method"] == "GET"
    assert calls[0]["body"] is None
    assert "x-api-key" not in calls[0]["headers"]


def test_api_key_header_and_trailing_slash_stripped() -> None:
    calls, opener = _make_recorder({"status": "ok", "uptime_s": 1})
    client = MailwomanClient(
        "https://geo.example.org/mailwoman/",
        api_key="secret-token",
        timeout=7.5,
        opener=opener,
    )
    client.health()

    assert calls[0]["url"] == "https://geo.example.org/mailwoman/health"
    assert calls[0]["headers"]["x-api-key"] == "secret-token"
    assert calls[0]["timeout"] == 7.5


def test_geocode_request_payload() -> None:
    calls, opener = _make_recorder({"lat": 38.8977, "lon": -77.0365})
    client = MailwomanClient(opener=opener)
    res = client.geocode(
        "1600 Pennsylvania Ave NW, Washington, DC 20500",
        include_standardized=True,
        postal_standard="usps-pub28",
        input_mode="formatted",
    )

    assert res["lat"] == 38.8977
    assert calls[0]["url"] == "http://localhost:9895/geocode"
    assert calls[0]["method"] == "POST"
    assert calls[0]["body"] == {
        "address": "1600 Pennsylvania Ave NW, Washington, DC 20500",
        "include_standardized": True,
        "postal_standard": "usps-pub28",
        "input_mode": "formatted",
    }


def test_parse_request_payload() -> None:
    calls, opener = _make_recorder({"input": "10 Downing St", "components": []})
    client = MailwomanClient(opener=opener)
    client.parse("10 Downing St", debug=True)

    assert calls[0]["url"] == "http://localhost:9895/parse"
    assert calls[0]["body"] == {"address": "10 Downing St", "debug": True}


def test_reverse_request_payload_and_validation() -> None:
    calls, opener = _make_recorder({"lat": 48.8566, "lon": 2.3522, "containment": "polygon", "hierarchy": []})
    client = MailwomanClient(opener=opener)
    client.reverse(48.8566, 2.3522, layers=["locality", "country"], limit=5, radius=250)

    assert calls[0]["url"] == "http://localhost:9895/reverse"
    assert calls[0]["body"] == {
        "lat": 48.8566,
        "lon": 2.3522,
        "layers": ["locality", "country"],
        "limit": 5,
        "radius": 250.0,
    }

    with pytest.raises(MailwomanValidationError):
        client.reverse(95.0, 0.0)
    with pytest.raises(MailwomanValidationError):
        client.reverse(0.0, -181.0)
    with pytest.raises(MailwomanValidationError):
        client.reverse(float("nan"), 0.0)


def test_standardize_request_with_address_or_components() -> None:
    calls, opener = _make_recorder({"single_line": "10 DOWNING ST, LONDON SW1A 2AA"})
    client = MailwomanClient(opener=opener)

    client.standardize(
        address="10 downing st london",
        country="gb",
        postal_standard="national",
    )
    assert calls[0]["url"] == "http://localhost:9895/standardize"
    assert calls[0]["body"] == {
        "address": "10 downing st london",
        "country": "GB",
        "postal_standard": "national",
    }

    client.standardize(components={"house_number": "10", "street": "Downing St"})
    assert calls[1]["body"] == {"components": {"house_number": "10", "street": "Downing St"}}

    with pytest.raises(MailwomanValidationError):
        client.standardize()


def test_validation_errors_on_constructor_and_empty_inputs() -> None:
    with pytest.raises(MailwomanValidationError):
        MailwomanClient("ftp://localhost:9895")
    with pytest.raises(MailwomanValidationError):
        MailwomanClient("file:///etc/passwd")
    with pytest.raises(MailwomanValidationError):
        MailwomanClient("http://")
    with pytest.raises(MailwomanValidationError):
        MailwomanClient(timeout=0.0)
    with pytest.raises(MailwomanValidationError):
        MailwomanClient(timeout=999.0)

    client = MailwomanClient()
    with pytest.raises(MailwomanValidationError):
        client.geocode("   ")
    with pytest.raises(MailwomanValidationError):
        client.parse("")


def test_http_error_parses_mailwoman_json_error() -> None:
    def failing_opener(request: urllib.request.Request, timeout: float) -> Any:
        body = json.dumps({"error": "address is required", "detail": "blank input"}).encode("utf-8")
        raise urllib.error.HTTPError(
            request.full_url,
            400,
            "Bad Request",
            hdrs=None,  # type: ignore[arg-type]
            fp=io.BytesIO(body),
        )

    client = MailwomanClient(opener=failing_opener)
    with pytest.raises(MailwomanAPIError) as exc_info:
        client.geocode("123 Main St")

    assert exc_info.value.status_code == 400
    assert exc_info.value.code == "MAILWOMAN_HTTP_400"
    assert exc_info.value.error == "address is required"
    assert exc_info.value.detail == "blank input"


def test_transport_and_invalid_json_errors() -> None:
    def connection_refused(request: urllib.request.Request, timeout: float) -> Any:
        raise urllib.error.URLError("Connection refused")

    client = MailwomanClient(opener=connection_refused)
    with pytest.raises(MailwomanTransportError):
        client.health()

    def bad_json(request: urllib.request.Request, timeout: float) -> _FakeHTTPResponse:
        return _FakeHTTPResponse(b"not-json")

    client_bad_json = MailwomanClient(opener=bad_json)
    with pytest.raises(MailwomanTransportError):
        client_bad_json.health()

    def list_json(request: urllib.request.Request, timeout: float) -> _FakeHTTPResponse:
        return _FakeHTTPResponse([1, 2, 3])

    client_list_json = MailwomanClient(opener=list_json)
    with pytest.raises(MailwomanTransportError):
        client_list_json.health()
