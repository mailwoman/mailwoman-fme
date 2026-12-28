"""FME PythonFactory / PythonCaller transformer adapter for Mailwoman."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from mailwoman_fme.client import (
    DEFAULT_BASE_URL,
    DEFAULT_TIMEOUT_SECONDS,
    MailwomanClient,
    MailwomanError,
    MailwomanValidationError,
)
from mailwoman_fme.feature import FMEFeatureProtocol, create_point

OUTPUT_PORT = "Output"
REJECTED_PORT = "<Rejected>"
VALID_OPERATIONS = ("geocode", "parse", "reverse", "standardize")

OUTPUT_ATTRIBUTES = (
    "mailwoman_lat",
    "mailwoman_lon",
    "mailwoman_resolution_tier",
    "mailwoman_epistemic_status",
    "mailwoman_standardized",
    "mailwoman_house_number",
    "mailwoman_street",
    "mailwoman_locality",
    "mailwoman_region",
    "mailwoman_postcode",
    "mailwoman_country",
    "mailwoman_error",
)

_PARAM_BASE_URL = "___MAILWOMAN_BASE_URL___"
_PARAM_API_KEY = "___MAILWOMAN_API_KEY___"
_PARAM_OPERATION = "___MAILWOMAN_OPERATION___"
_PARAM_ADDRESS_ATTR = "___MAILWOMAN_ADDRESS_ATTR___"
_PARAM_LAT_ATTR = "___MAILWOMAN_LAT_ATTR___"
_PARAM_LON_ATTR = "___MAILWOMAN_LON_ATTR___"
_PARAM_COUNTRY_ATTR = "___MAILWOMAN_COUNTRY_ATTR___"
_PARAM_INCLUDE_STANDARDIZED = "___MAILWOMAN_INCLUDE_STANDARDIZED___"
_PARAM_POSTAL_STANDARD = "___MAILWOMAN_POSTAL_STANDARD___"
_PARAM_SET_GEOMETRY = "___MAILWOMAN_SET_GEOMETRY___"
_PARAM_REJECT_UNMATCHED = "___MAILWOMAN_REJECT_UNMATCHED___"
_PARAM_TIMEOUT = "___MAILWOMAN_TIMEOUT___"

_INTERNAL_PARAM_ATTRS = (
    _PARAM_BASE_URL,
    _PARAM_API_KEY,
    _PARAM_OPERATION,
    _PARAM_ADDRESS_ATTR,
    _PARAM_LAT_ATTR,
    _PARAM_LON_ATTR,
    _PARAM_COUNTRY_ATTR,
    _PARAM_INCLUDE_STANDARDIZED,
    _PARAM_POSTAL_STANDARD,
    _PARAM_SET_GEOMETRY,
    _PARAM_REJECT_UNMATCHED,
    _PARAM_TIMEOUT,
)

try:
    from fme import BaseTransformer as _FMEBaseTransformer  # type: ignore[import-not-found]
except ImportError:

    class _FMEBaseTransformer:
        """Fallback base class when running outside Safe Software's FME Python runtime."""

        def pyoutput(self, feature: Any, output_tag: str = OUTPUT_PORT) -> None:
            """Emit a feature; overridden by FME or tests."""


@dataclass(frozen=True)
class _FeatureConfig:
    base_url: str
    api_key: str | None
    operation: str
    address_attribute: str
    lat_attribute: str
    lon_attribute: str
    country_attribute: str | None
    include_standardized: bool
    postal_standard: str | None
    set_geometry: bool
    reject_unmatched: bool
    timeout: float


def _parse_bool(value: Any, default: bool) -> bool:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        return value
    normalized = str(value).strip().lower()
    if normalized in {"1", "true", "yes", "y", "on"}:
        return True
    if normalized in {"0", "false", "no", "n", "off"}:
        return False
    return default


def _parse_optional_str(value: Any, default: str | None) -> str | None:
    if value is None:
        return default
    text = str(value).strip()
    return text if text else default


def _parse_float_setting(value: Any, default: float) -> float:
    if value is None or value == "":
        return default
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise MailwomanValidationError(f"invalid numeric parameter value: {value!r}") from exc
    if not math.isfinite(parsed):
        raise MailwomanValidationError(f"parameter must be finite: {value!r}")
    return parsed


def _is_finite_number(value: Any) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(float(value))
    )


def _normalize_components(raw_components: Any) -> dict[str, str]:
    """Normalize either a dict or a list of ``{tag, value}`` parse entries into a flat dict."""
    if isinstance(raw_components, dict):
        result: dict[str, str] = {}
        for key, value in raw_components.items():
            if value is not None and str(value).strip():
                result[str(key)] = str(value)
        return result

    if isinstance(raw_components, list):
        grouped: dict[str, list[str]] = {}
        for entry in raw_components:
            if not isinstance(entry, dict):
                continue
            tag = entry.get("tag")
            val = entry.get("value")
            if isinstance(tag, str) and val is not None and str(val).strip():
                grouped.setdefault(tag, []).append(str(val))
        return {tag: " ".join(values) for tag, values in grouped.items()}

    return {}


def _assemble_street(components: dict[str, str]) -> str | None:
    if components.get("street"):
        return components["street"]
    parts = [
        components[key]
        for key in ("street_prefix", "street_name", "street_suffix")
        if components.get(key)
    ]
    if parts:
        return " ".join(parts)
    if components.get("road"):
        return components["road"]
    return None


def _extract_coordinates_from_feature(
    feature: FMEFeatureProtocol,
    lat_attribute: str,
    lon_attribute: str,
) -> tuple[float, float]:
    raw_lat = feature.getAttribute(lat_attribute) if lat_attribute else None
    raw_lon = feature.getAttribute(lon_attribute) if lon_attribute else None

    if raw_lat not in (None, "") and raw_lon not in (None, ""):
        try:
            return float(raw_lat), float(raw_lon)
        except (TypeError, ValueError) as exc:
            raise MailwomanValidationError(
                f"invalid coordinate attributes {lat_attribute}={raw_lat!r}, "
                f"{lon_attribute}={raw_lon!r}"
            ) from exc

    get_coord = getattr(feature, "getCoordinate", None)
    if callable(get_coord):
        try:
            coord = get_coord(0)
            if isinstance(coord, (tuple, list)) and len(coord) >= 2:
                return float(coord[1]), float(coord[0])
        except (IndexError, TypeError, ValueError):
            pass

    get_geom = getattr(feature, "getGeometry", None)
    if callable(get_geom):
        geom = get_geom()
        if geom is not None and hasattr(geom, "getX") and hasattr(geom, "getY"):
            return float(geom.getY()), float(geom.getX())

    raise MailwomanValidationError(
        f"missing coordinates: set {lat_attribute}/{lon_attribute} attributes or point geometry"
    )


class MailwomanTransformer(_FMEBaseTransformer):
    """FME custom transformer implementation backed by a Mailwoman HTTP API."""

    def __init__(
        self,
        *,
        base_url: str = DEFAULT_BASE_URL,
        api_key: str | None = None,
        operation: str = "geocode",
        address_attribute: str = "address",
        lat_attribute: str = "lat",
        lon_attribute: str = "lon",
        country_attribute: str | None = None,
        include_standardized: bool = True,
        postal_standard: str | None = "national",
        set_geometry: bool = True,
        reject_unmatched: bool = False,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        client: MailwomanClient | None = None,
        point_factory: Callable[[float, float], Any] | None = None,
        output_handler: Callable[[Any, str], None] | None = None,
    ) -> None:
        super().__init__()
        self._default_config = _FeatureConfig(
            base_url=base_url,
            api_key=api_key,
            operation=operation,
            address_attribute=address_attribute,
            lat_attribute=lat_attribute,
            lon_attribute=lon_attribute,
            country_attribute=country_attribute,
            include_standardized=include_standardized,
            postal_standard=postal_standard,
            set_geometry=set_geometry,
            reject_unmatched=reject_unmatched,
            timeout=timeout,
        )
        self._injected_client = client
        self._client_cache: dict[tuple[str, str | None, float], MailwomanClient] = {}
        self._point_factory = point_factory or create_point
        self._output_handler = output_handler

    def input(self, feature: FMEFeatureProtocol) -> None:
        """Process one incoming FME feature and route it to ``Output`` or ``<Rejected>``."""
        try:
            config = self._read_feature_config(feature)
            operation = config.operation.strip().lower()
            if operation not in VALID_OPERATIONS:
                raise MailwomanValidationError(
                    f"unsupported operation {config.operation!r}; expected one of "
                    f"{', '.join(VALID_OPERATIONS)}"
                )

            client = self._get_client(config)
            if operation == "geocode":
                self._process_geocode(feature, client, config)
            elif operation == "parse":
                self._process_parse(feature, client, config)
            elif operation == "reverse":
                self._process_reverse(feature, client, config)
            else:
                self._process_standardize(feature, client, config)

            self._clear_error_attributes(feature)
            self._emit(feature, OUTPUT_PORT)
        except MailwomanError as exc:
            self._reject(feature, exc.code, str(exc))
        except Exception as exc:  # pragma: no cover - defensive guard for FME runtime
            self._reject(feature, "MAILWOMAN_UNEXPECTED_ERROR", str(exc))

    def close(self) -> None:
        """Finalize transformer execution after all features have been processed."""
        self._client_cache.clear()

    def process_feature(self, feature: FMEFeatureProtocol) -> tuple[FMEFeatureProtocol, str]:
        """Process a single feature and return ``(feature, port_name)`` directly."""
        captured: list[tuple[FMEFeatureProtocol, str]] = []
        previous_handler = self._output_handler
        self._output_handler = lambda feat, port: captured.append((feat, port))
        try:
            self.input(feature)
        finally:
            self._output_handler = previous_handler
        return captured[0]

    def _read_feature_config(self, feature: FMEFeatureProtocol) -> _FeatureConfig:
        base = self._default_config
        raw = {name: feature.getAttribute(name) for name in _INTERNAL_PARAM_ATTRS}

        remove_attr = getattr(feature, "removeAttribute", None)
        if callable(remove_attr):
            for name in _INTERNAL_PARAM_ATTRS:
                if raw[name] is not None:
                    remove_attr(name)

        return _FeatureConfig(
            base_url=_parse_optional_str(raw[_PARAM_BASE_URL], base.base_url) or base.base_url,
            api_key=_parse_optional_str(raw[_PARAM_API_KEY], base.api_key),
            operation=_parse_optional_str(raw[_PARAM_OPERATION], base.operation) or base.operation,
            address_attribute=(
                _parse_optional_str(raw[_PARAM_ADDRESS_ATTR], base.address_attribute)
                or base.address_attribute
            ),
            lat_attribute=(
                _parse_optional_str(raw[_PARAM_LAT_ATTR], base.lat_attribute)
                or base.lat_attribute
            ),
            lon_attribute=(
                _parse_optional_str(raw[_PARAM_LON_ATTR], base.lon_attribute)
                or base.lon_attribute
            ),
            country_attribute=_parse_optional_str(
                raw[_PARAM_COUNTRY_ATTR], base.country_attribute
            ),
            include_standardized=_parse_bool(
                raw[_PARAM_INCLUDE_STANDARDIZED], base.include_standardized
            ),
            postal_standard=_parse_optional_str(raw[_PARAM_POSTAL_STANDARD], base.postal_standard),
            set_geometry=_parse_bool(raw[_PARAM_SET_GEOMETRY], base.set_geometry),
            reject_unmatched=_parse_bool(raw[_PARAM_REJECT_UNMATCHED], base.reject_unmatched),
            timeout=_parse_float_setting(raw[_PARAM_TIMEOUT], base.timeout),
        )

    def _get_client(self, config: _FeatureConfig) -> MailwomanClient:
        if self._injected_client is not None:
            return self._injected_client
        cache_key = (config.base_url, config.api_key, config.timeout)
        client = self._client_cache.get(cache_key)
        if client is None:
            client = MailwomanClient(
                base_url=config.base_url,
                api_key=config.api_key,
                timeout=config.timeout,
            )
            self._client_cache[cache_key] = client
        return client

    def _read_required_address(
        self,
        feature: FMEFeatureProtocol,
        address_attribute: str,
    ) -> str:
        raw_address = feature.getAttribute(address_attribute)
        address = str(raw_address).strip() if raw_address is not None else ""
        if not address:
            raise MailwomanValidationError(
                f"missing or empty address attribute {address_attribute!r}"
            )
        return address

    def _process_geocode(
        self,
        feature: FMEFeatureProtocol,
        client: MailwomanClient,
        config: _FeatureConfig,
    ) -> None:
        address = self._read_required_address(feature, config.address_attribute)
        response = client.geocode(
            address,
            include_standardized=config.include_standardized,
            postal_standard=config.postal_standard if config.include_standardized else None,
        )

        lat = response.get("lat")
        lon = response.get("lon")
        resolution_tier = response.get("resolution_tier")
        epistemic_status = response.get("epistemic_status")
        components = _normalize_components(response.get("components"))

        standardized_block = response.get("standardized")
        standardized_text: str | None = None
        if isinstance(standardized_block, dict):
            standardized_text = (
                standardized_block.get("single_line") or standardized_block.get("formatted")
            )

        self._write_common_attributes(
            feature,
            lat=lat,
            lon=lon,
            resolution_tier=resolution_tier,
            epistemic_status=epistemic_status,
            standardized=standardized_text,
            house_number=response.get("house_number") or components.get("house_number"),
            street=response.get("street") or _assemble_street(components),
            locality=response.get("locality") or components.get("locality"),
            region=response.get("region") or components.get("region"),
            postcode=response.get("postcode") or components.get("postcode"),
            country=response.get("countryCode") or components.get("country"),
        )

        has_coords = _is_finite_number(lat) and _is_finite_number(lon)
        if config.reject_unmatched and (resolution_tier == "unmatched" or not has_coords):
            raise MailwomanError(
                f"address did not match coordinates (resolution_tier={resolution_tier!r})",
                code="MAILWOMAN_UNMATCHED",
            )

        if config.set_geometry and has_coords:
            self._assign_point_geometry(feature, float(lon), float(lat))

    def _process_parse(
        self,
        feature: FMEFeatureProtocol,
        client: MailwomanClient,
        config: _FeatureConfig,
    ) -> None:
        address = self._read_required_address(feature, config.address_attribute)
        response = client.parse(address)
        components = _normalize_components(response.get("components"))

        self._write_common_attributes(
            feature,
            lat=None,
            lon=None,
            resolution_tier=None,
            epistemic_status=None,
            standardized=None,
            house_number=components.get("house_number"),
            street=_assemble_street(components),
            locality=components.get("locality"),
            region=components.get("region"),
            postcode=components.get("postcode"),
            country=components.get("country"),
        )

    def _process_reverse(
        self,
        feature: FMEFeatureProtocol,
        client: MailwomanClient,
        config: _FeatureConfig,
    ) -> None:
        lat, lon = _extract_coordinates_from_feature(
            feature,
            config.lat_attribute,
            config.lon_attribute,
        )
        response = client.reverse(lat, lon)
        hierarchy = response.get("hierarchy")
        places = hierarchy if isinstance(hierarchy, list) else []

        locality: str | None = None
        region: str | None = None
        country: str | None = None
        deepest_placetype: str | None = None

        for place in places:
            if not isinstance(place, dict):
                continue
            placetype = place.get("placetype")
            name = place.get("name")
            place_country = place.get("country")

            if deepest_placetype is None and isinstance(placetype, str):
                deepest_placetype = placetype
            if not country and isinstance(place_country, str) and place_country.strip():
                country = place_country.strip().upper()

            if placetype in ("locality", "localadmin") and locality is None and name:
                locality = str(name)
            elif placetype == "region" and region is None and name:
                region = str(name)
            elif placetype == "country" and country is None and name:
                country = str(name)

        containment = response.get("containment")
        resolved_lat = response.get("lat", lat)
        resolved_lon = response.get("lon", lon)

        self._write_common_attributes(
            feature,
            lat=resolved_lat,
            lon=resolved_lon,
            resolution_tier=deepest_placetype or containment,
            epistemic_status=containment,
            standardized=response.get("formatted"),
            house_number=None,
            street=None,
            locality=locality,
            region=region,
            postcode=None,
            country=country,
        )

        if config.reject_unmatched and not places:
            raise MailwomanError(
                "reverse lookup returned an empty administrative hierarchy",
                code="MAILWOMAN_UNMATCHED",
            )

    def _process_standardize(
        self,
        feature: FMEFeatureProtocol,
        client: MailwomanClient,
        config: _FeatureConfig,
    ) -> None:
        address = self._read_required_address(feature, config.address_attribute)
        country_hint: str | None = None
        if config.country_attribute:
            raw_country = feature.getAttribute(config.country_attribute)
            if raw_country is not None and str(raw_country).strip():
                country_hint = str(raw_country).strip().upper()

        response = client.standardize(
            address=address,
            country=country_hint,
            postal_standard=config.postal_standard,
        )
        components = _normalize_components(response.get("components"))
        parsed_components = _normalize_components(response.get("parsed_components"))
        merged = {**parsed_components, **components}

        lat = response.get("lat")
        lon = response.get("lon")
        standardized_text = response.get("single_line") or response.get("formatted")

        self._write_common_attributes(
            feature,
            lat=lat,
            lon=lon,
            resolution_tier=response.get("resolution_tier"),
            epistemic_status=response.get("epistemic_status"),
            standardized=standardized_text,
            house_number=merged.get("house_number"),
            street=_assemble_street(merged),
            locality=merged.get("locality"),
            region=merged.get("region"),
            postcode=merged.get("postcode"),
            country=response.get("countryCode") or merged.get("country"),
        )

        has_coords = _is_finite_number(lat) and _is_finite_number(lon)
        if config.set_geometry and has_coords:
            self._assign_point_geometry(feature, float(lon), float(lat))

    def _write_common_attributes(
        self,
        feature: FMEFeatureProtocol,
        *,
        lat: Any,
        lon: Any,
        resolution_tier: Any,
        epistemic_status: Any,
        standardized: Any,
        house_number: Any,
        street: Any,
        locality: Any,
        region: Any,
        postcode: Any,
        country: Any,
    ) -> None:
        if _is_finite_number(lat):
            feature.setAttribute("mailwoman_lat", float(lat))
        if _is_finite_number(lon):
            feature.setAttribute("mailwoman_lon", float(lon))

        optional_strings = {
            "mailwoman_resolution_tier": resolution_tier,
            "mailwoman_epistemic_status": epistemic_status,
            "mailwoman_standardized": standardized,
            "mailwoman_house_number": house_number,
            "mailwoman_street": street,
            "mailwoman_locality": locality,
            "mailwoman_region": region,
            "mailwoman_postcode": postcode,
            "mailwoman_country": country,
        }
        for attr_name, value in optional_strings.items():
            if value is not None and str(value) != "":
                feature.setAttribute(attr_name, str(value))

    def _assign_point_geometry(
        self,
        feature: FMEFeatureProtocol,
        lon: float,
        lat: float,
    ) -> None:
        point = self._point_factory(lon, lat)
        feature.setGeometry(point)
        set_coord_sys = getattr(feature, "setCoordSys", None)
        if callable(set_coord_sys):
            set_coord_sys("LL84")

    def _clear_error_attributes(self, feature: FMEFeatureProtocol) -> None:
        feature.setAttribute("mailwoman_error", "")
        feature.setAttribute("fme_rejection_code", "")
        feature.setAttribute("fme_rejection_message", "")

    def _reject(self, feature: FMEFeatureProtocol, code: str, message: str) -> None:
        feature.setAttribute("mailwoman_error", message)
        feature.setAttribute("fme_rejection_code", code)
        feature.setAttribute("fme_rejection_message", message)
        self._emit(feature, REJECTED_PORT)

    def _emit(self, feature: FMEFeatureProtocol, output_tag: str) -> None:
        if self._output_handler is not None:
            self._output_handler(feature, output_tag)
            return
        try:
            self.pyoutput(feature, output_tag=output_tag)
        except TypeError:
            self.pyoutput(feature)
