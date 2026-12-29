"""Pure-stdlib HTTP client for a self-hosted Mailwoman HTTP API."""

from __future__ import annotations

import json
import math
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

DEFAULT_BASE_URL = "http://localhost:9895"
DEFAULT_TIMEOUT_SECONDS = 15.0
MIN_TIMEOUT_SECONDS = 0.1
MAX_TIMEOUT_SECONDS = 300.0
USER_AGENT = "mailwoman-fme/0.1.0"


class MailwomanError(Exception):
    """Base error raised by Mailwoman FME operations."""

    def __init__(self, message: str, *, code: str = "MAILWOMAN_ERROR") -> None:
        super().__init__(message)
        self.code = code


class MailwomanValidationError(MailwomanError):
    """Raised when caller-supplied arguments fail local validation."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="MAILWOMAN_VALIDATION_ERROR")


class MailwomanAPIError(MailwomanError):
    """Raised when the Mailwoman HTTP API returns an error status."""

    def __init__(
        self,
        status_code: int,
        error: str,
        *,
        detail: str | None = None,
        body: str = "",
    ) -> None:
        summary = f"HTTP {status_code}: {error}"
        if detail:
            summary = f"{summary} ({detail})"
        super().__init__(summary, code=f"MAILWOMAN_HTTP_{status_code}")
        self.status_code = status_code
        self.error = error
        self.detail = detail
        self.body = body


class MailwomanTransportError(MailwomanError):
    """Raised when the Mailwoman HTTP API cannot be reached or returns invalid JSON."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="MAILWOMAN_TRANSPORT_ERROR")


def _validate_base_url(base_url: str) -> str:
    cleaned = base_url.strip().rstrip("/")
    if not cleaned:
        raise MailwomanValidationError("base_url must be a non-empty HTTP(S) URL")
    parsed = urllib.parse.urlsplit(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise MailwomanValidationError("base_url must start with http:// or https://")
    return cleaned


def _open_http_request(request: urllib.request.Request, timeout: float) -> Any:
    scheme = urllib.parse.urlsplit(request.full_url).scheme
    if scheme not in {"http", "https"}:
        raise MailwomanValidationError(f"unsupported URL scheme: {scheme!r}")
    return urllib.request.urlopen(request, timeout=timeout)  # nosec B310


def _validate_timeout(timeout: float) -> float:
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise MailwomanValidationError("timeout must be a finite number")
    value = float(timeout)
    if not math.isfinite(value) or value < MIN_TIMEOUT_SECONDS or value > MAX_TIMEOUT_SECONDS:
        raise MailwomanValidationError(
            f"timeout must be between {MIN_TIMEOUT_SECONDS} and {MAX_TIMEOUT_SECONDS} seconds"
        )
    return value


def _validate_coordinates(lat: float, lon: float) -> tuple[float, float]:
    if isinstance(lat, bool) or isinstance(lon, bool):
        raise MailwomanValidationError("lat and lon must be finite WGS-84 numbers")
    try:
        lat_f = float(lat)
        lon_f = float(lon)
    except (TypeError, ValueError) as exc:
        raise MailwomanValidationError("lat and lon must be finite WGS-84 numbers") from exc

    if not math.isfinite(lat_f) or not math.isfinite(lon_f):
        raise MailwomanValidationError("lat and lon must be finite WGS-84 numbers")
    if lat_f < -90.0 or lat_f > 90.0 or lon_f < -180.0 or lon_f > 180.0:
        raise MailwomanValidationError("lat must be in [-90, 90] and lon in [-180, 180]")
    return lat_f, lon_f


class MailwomanClient:
    """Synchronous HTTP client for Mailwoman's REST API using Python stdlib only."""

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        *,
        api_key: str | None = None,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        opener: Callable[..., Any] | None = None,
    ) -> None:
        self.base_url = _validate_base_url(base_url)
        self.api_key = api_key.strip() if isinstance(api_key, str) and api_key.strip() else None
        self.timeout = _validate_timeout(timeout)
        self._opener = opener or _open_http_request

    def health(self) -> dict[str, Any]:
        """Call ``GET /health`` and return liveness and engine health fields."""
        return self._request("GET", "/health")

    def parse(
        self,
        address: str,
        *,
        input_mode: str | None = None,
        debug: bool = False,
    ) -> dict[str, Any]:
        """Call ``POST /parse`` to segment a postal address into labeled components."""
        trimmed = address.strip() if isinstance(address, str) else ""
        if not trimmed:
            raise MailwomanValidationError("address must be a non-empty string")
        payload: dict[str, Any] = {"address": trimmed}
        if input_mode:
            payload["input_mode"] = input_mode
        if debug:
            payload["debug"] = True
        return self._request("POST", "/parse", payload)

    def geocode(
        self,
        address: str,
        *,
        input_mode: str | None = None,
        include_standardized: bool = False,
        postal_standard: str | None = None,
        include_tree: bool = False,
        include_positions: bool = False,
        position_preference: str | None = None,
        profile: str | None = None,
        allow_osm_standardization: bool = False,
        bias: list[dict[str, float]] | None = None,
        parent: dict[str, Any] | None = None,
        outcome_hint: str | None = None,
        outcome_filter: list[str] | None = None,
        include_access_hint: bool = False,
        access_hint_router: str | None = None,
    ) -> dict[str, Any]:
        """Call ``POST /geocode`` to resolve a postal address to coordinates and components."""
        trimmed = address.strip() if isinstance(address, str) else ""
        if not trimmed:
            raise MailwomanValidationError("address must be a non-empty string")
        payload: dict[str, Any] = {"address": trimmed}
        if input_mode:
            payload["input_mode"] = input_mode
        if include_standardized:
            payload["include_standardized"] = True
        if postal_standard:
            payload["postal_standard"] = postal_standard
        if include_tree:
            payload["include_tree"] = True
        if include_positions:
            payload["include_positions"] = True
        if position_preference:
            payload["position_preference"] = position_preference
        if profile:
            payload["profile"] = profile
        if allow_osm_standardization:
            payload["allow_osm_standardization"] = True
        if bias is not None:
            payload["bias"] = bias
        if parent is not None:
            payload["parent"] = parent
        if outcome_hint:
            payload["outcome_hint"] = outcome_hint
        if outcome_filter is not None:
            payload["outcome_filter"] = outcome_filter
        if include_access_hint:
            payload["include_access_hint"] = True
        if access_hint_router:
            payload["access_hint_router"] = access_hint_router
        return self._request("POST", "/geocode", payload)

    def reverse(
        self,
        lat: float,
        lon: float,
        *,
        layers: list[str] | None = None,
        limit: int | None = None,
        radius: float | None = None,
    ) -> dict[str, Any]:
        """Call ``POST /reverse`` to resolve WGS-84 coordinates to an administrative hierarchy."""
        lat_f, lon_f = _validate_coordinates(lat, lon)
        payload: dict[str, Any] = {"lat": lat_f, "lon": lon_f}
        if layers:
            payload["layers"] = list(layers)
        if limit is not None:
            payload["limit"] = int(limit)
        if radius is not None:
            payload["radius"] = float(radius)
        return self._request("POST", "/reverse", payload)

    def standardize(
        self,
        *,
        address: str | None = None,
        components: dict[str, str | list[str]] | None = None,
        country: str | None = None,
        postal_standard: str | None = None,
        input_mode: str | None = None,
        allow_osm_standardization: bool = False,
    ) -> dict[str, Any]:
        """Call ``POST /standardize`` to verify and format an address string or component dict."""
        trimmed = address.strip() if isinstance(address, str) else ""
        has_components = isinstance(components, dict) and len(components) > 0
        if not trimmed and not has_components:
            raise MailwomanValidationError("either address or non-empty components is required")

        payload: dict[str, Any] = {}
        if trimmed:
            payload["address"] = trimmed
        if has_components:
            payload["components"] = components
        if country and country.strip():
            payload["country"] = country.strip().upper()
        if postal_standard:
            payload["postal_standard"] = postal_standard
        if input_mode:
            payload["input_mode"] = input_mode
        if allow_osm_standardization:
            payload["allow_osm_standardization"] = True
        return self._request("POST", "/standardize", payload)

    def _request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        headers = {
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        if self.api_key:
            headers["X-API-Key"] = self.api_key

        data: bytes | None = None
        if payload is not None:
            headers["Content-Type"] = "application/json; charset=utf-8"
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")

        request = urllib.request.Request(url, data=data, headers=headers, method=method)

        try:
            with self._opener(request, timeout=self.timeout) as response:
                raw_bytes = response.read()
        except urllib.error.HTTPError as exc:
            raw_error = _read_http_error_body(exc)
            error_msg, detail = _parse_api_error_body(raw_error, exc.reason)
            raise MailwomanAPIError(
                exc.code,
                error_msg,
                detail=detail,
                body=raw_error,
            ) from exc
        except urllib.error.URLError as exc:
            raise MailwomanTransportError(f"Failed to connect to Mailwoman API at {url}: {exc.reason}") from exc
        except (TimeoutError, OSError) as exc:
            raise MailwomanTransportError(f"Mailwoman API request to {url} failed: {exc}") from exc

        try:
            decoded = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise MailwomanTransportError(f"Mailwoman API returned invalid JSON for {method} {path}") from exc

        if not isinstance(decoded, dict):
            raise MailwomanTransportError(f"Mailwoman API returned unexpected payload type for {method} {path}")
        return decoded


def _read_http_error_body(exc: urllib.error.HTTPError) -> str:
    try:
        raw = exc.read()
        if isinstance(raw, bytes):
            return raw.decode("utf-8", errors="replace")
        return str(raw)
    except OSError:
        return ""


def _parse_api_error_body(raw_body: str, reason: Any) -> tuple[str, str | None]:
    if raw_body:
        try:
            parsed = json.loads(raw_body)
            if isinstance(parsed, dict):
                error = parsed.get("error")
                detail = parsed.get("detail")
                error_str = str(error) if error is not None else str(reason or "API error")
                detail_str = str(detail) if detail is not None else None
                return error_str, detail_str
        except json.JSONDecodeError:
            pass
    return str(reason or "API error"), raw_body or None
