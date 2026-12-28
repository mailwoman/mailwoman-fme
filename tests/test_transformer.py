"""Unit tests for MailwomanTransformer using duck-typed FME feature mocks."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from mailwoman_fme import (
    OUTPUT_PORT,
    REJECTED_PORT,
    InMemoryFeature,
    MailwomanClient,
    MailwomanTransformer,
    PointGeometry,
)


class _StubResponse:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> _StubResponse:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        return None


def _client_returning(payload: dict[str, Any]) -> MailwomanClient:
    def opener(request: urllib.request.Request, timeout: float) -> _StubResponse:
        return _StubResponse(payload)

    return MailwomanClient(opener=opener)


def test_geocode_sets_attributes_and_point_geometry() -> None:
    payload = {
        "input": "1600 Pennsylvania Ave NW, Washington, DC 20500",
        "lat": 38.8976763,
        "lon": -77.0365298,
        "resolution_tier": "address_point",
        "epistemic_status": "designated",
        "house_number": "1600",
        "street": "Pennsylvania Ave NW",
        "locality": "Washington",
        "region": "DC",
        "postcode": "20500",
        "countryCode": "US",
        "components": {
            "house_number": "1600",
            "street": "Pennsylvania Ave NW",
            "locality": "Washington",
            "region": "DC",
            "postcode": "20500",
        },
        "standardized": {
            "action": "CONFIRM",
            "basis": "register",
            "single_line": "1600 PENNSYLVANIA AVE NW, WASHINGTON DC 20500",
            "formatted": "1600 PENNSYLVANIA AVE NW\nWASHINGTON DC 20500",
        },
    }
    transformer = MailwomanTransformer(
        operation="geocode",
        client=_client_returning(payload),
    )
    feature = InMemoryFeature({"address": "1600 Pennsylvania Ave NW, Washington, DC 20500"})

    out_feature, port = transformer.process_feature(feature)

    assert port == OUTPUT_PORT
    assert out_feature.getAttribute("mailwoman_lat") == 38.8976763
    assert out_feature.getAttribute("mailwoman_lon") == -77.0365298
    assert out_feature.getAttribute("mailwoman_resolution_tier") == "address_point"
    assert out_feature.getAttribute("mailwoman_epistemic_status") == "designated"
    assert (
        out_feature.getAttribute("mailwoman_standardized")
        == "1600 PENNSYLVANIA AVE NW, WASHINGTON DC 20500"
    )
    assert out_feature.getAttribute("mailwoman_house_number") == "1600"
    assert out_feature.getAttribute("mailwoman_street") == "Pennsylvania Ave NW"
    assert out_feature.getAttribute("mailwoman_locality") == "Washington"
    assert out_feature.getAttribute("mailwoman_region") == "DC"
    assert out_feature.getAttribute("mailwoman_postcode") == "20500"
    assert out_feature.getAttribute("mailwoman_country") == "US"
    assert out_feature.getAttribute("mailwoman_error") == ""

    geom = out_feature.getGeometry()
    assert isinstance(geom, PointGeometry)
    assert geom.getX() == -77.0365298
    assert geom.getY() == 38.8976763
    assert out_feature.getCoordSys() == "LL84"


def test_geocode_respects_set_geometry_false_and_reject_unmatched() -> None:
    unmatched_payload = {
        "input": "Nowhere Land",
        "lat": None,
        "lon": None,
        "resolution_tier": "unmatched",
        "epistemic_status": "unknown",
        "components": {},
    }

    keep_transformer = MailwomanTransformer(
        operation="geocode",
        set_geometry=False,
        reject_unmatched=False,
        client=_client_returning(unmatched_payload),
    )
    feat1, port1 = keep_transformer.process_feature(InMemoryFeature({"address": "Nowhere Land"}))
    assert port1 == OUTPUT_PORT
    assert feat1.getGeometry() is None
    assert feat1.getAttribute("mailwoman_resolution_tier") == "unmatched"

    reject_transformer = MailwomanTransformer(
        operation="geocode",
        reject_unmatched=True,
        client=_client_returning(unmatched_payload),
    )
    feat2, port2 = reject_transformer.process_feature(InMemoryFeature({"address": "Nowhere Land"}))
    assert port2 == REJECTED_PORT
    assert feat2.getAttribute("fme_rejection_code") == "MAILWOMAN_UNMATCHED"
    assert "unmatched" in feat2.getAttribute("mailwoman_error")


def test_parse_operation_maps_component_list() -> None:
    parse_payload = {
        "input": "221B Baker St, London NW1 6XE, UK",
        "components": [
            {"tag": "house_number", "value": "221B"},
            {"tag": "street_name", "value": "Baker"},
            {"tag": "street_suffix", "value": "St"},
            {"tag": "locality", "value": "London"},
            {"tag": "postcode", "value": "NW1 6XE"},
            {"tag": "country", "value": "UK"},
        ],
        "tree": {"raw": "221B Baker St, London NW1 6XE, UK", "roots": []},
        "debug": None,
    }
    transformer = MailwomanTransformer(operation="parse", client=_client_returning(parse_payload))
    feat, port = transformer.process_feature(
        InMemoryFeature({"address": "221B Baker St, London NW1 6XE, UK"})
    )

    assert port == OUTPUT_PORT
    assert feat.getAttribute("mailwoman_house_number") == "221B"
    assert feat.getAttribute("mailwoman_street") == "Baker St"
    assert feat.getAttribute("mailwoman_locality") == "London"
    assert feat.getAttribute("mailwoman_postcode") == "NW1 6XE"
    assert feat.getAttribute("mailwoman_country") == "UK"
    assert feat.getAttribute("mailwoman_error") == ""


def test_reverse_operation_reads_attributes_or_geometry() -> None:
    reverse_payload = {
        "lat": 48.8566,
        "lon": 2.3522,
        "containment": "polygon",
        "hierarchy": [
            {
                "id": 101751119,
                "name": "Paris",
                "placetype": "locality",
                "country": "FR",
                "lat": 48.8566,
                "lon": 2.3522,
                "distanceKm": 0.1,
            },
            {
                "id": 85683497,
                "name": "Île-de-France",
                "placetype": "region",
                "country": "FR",
                "lat": 48.8,
                "lon": 2.4,
                "distanceKm": 5.0,
            },
            {
                "id": 85633147,
                "name": "France",
                "placetype": "country",
                "country": "FR",
                "lat": 46.6,
                "lon": 2.2,
                "distanceKm": 250.0,
            },
        ],
        "formatted": "Paris, Île-de-France, France",
    }
    transformer = MailwomanTransformer(
        operation="reverse",
        client=_client_returning(reverse_payload),
    )

    # 1. Coordinates from feature attributes
    feat_attr = InMemoryFeature({"lat": "48.8566", "lon": "2.3522"})
    out1, port1 = transformer.process_feature(feat_attr)
    assert port1 == OUTPUT_PORT
    assert out1.getAttribute("mailwoman_locality") == "Paris"
    assert out1.getAttribute("mailwoman_region") == "Île-de-France"
    assert out1.getAttribute("mailwoman_country") == "FR"
    assert out1.getAttribute("mailwoman_standardized") == "Paris, Île-de-France, France"
    assert out1.getAttribute("mailwoman_resolution_tier") == "locality"
    assert out1.getAttribute("mailwoman_epistemic_status") == "polygon"

    # 2. Fallback to existing point geometry when lat/lon attributes are absent
    feat_geom = InMemoryFeature({}, geometry=PointGeometry(x=2.3522, y=48.8566))
    out2, port2 = transformer.process_feature(feat_geom)
    assert port2 == OUTPUT_PORT
    assert out2.getAttribute("mailwoman_locality") == "Paris"


def test_standardize_operation_maps_standardized_fields_and_country_hint() -> None:
    captured_requests: list[dict[str, Any]] = []

    def opener(request: urllib.request.Request, timeout: float) -> _StubResponse:
        assert request.data is not None
        captured_requests.append(json.loads(request.data.decode("utf-8")))
        return _StubResponse(
            {
                "action": "FIX",
                "basis": "register",
                "single_line": "10 RUE DE RIVOLI, 75004 PARIS",
                "formatted": "10 RUE DE RIVOLI\n75004 PARIS",
                "components": {
                    "house_number": "10",
                    "street": "RUE DE RIVOLI",
                    "postcode": "75004",
                    "locality": "PARIS",
                },
                "parsed_components": {"house_number": "10", "street": "rue de rivoli"},
                "countryCode": "FR",
                "lat": 48.8559,
                "lon": 2.3578,
                "resolution_tier": "address_point",
                "epistemic_status": "designated",
            }
        )

    transformer = MailwomanTransformer(
        operation="standardize",
        country_attribute="iso_cc",
        postal_standard="afnor-nf-z-10-011",
        client=MailwomanClient(opener=opener),
    )
    feature = InMemoryFeature({"address": "10 rue de rivoli 75004 paris", "iso_cc": "fr"})

    out_feature, port = transformer.process_feature(feature)
    assert port == OUTPUT_PORT
    assert captured_requests[0]["country"] == "FR"
    assert captured_requests[0]["postal_standard"] == "afnor-nf-z-10-011"
    assert out_feature.getAttribute("mailwoman_standardized") == "10 RUE DE RIVOLI, 75004 PARIS"
    assert out_feature.getAttribute("mailwoman_street") == "RUE DE RIVOLI"
    assert out_feature.getAttribute("mailwoman_country") == "FR"
    assert isinstance(out_feature.getGeometry(), PointGeometry)


def test_fmx_injected_internal_parameters_are_honored_and_stripped() -> None:
    transformer = MailwomanTransformer(
        operation="geocode",
        client=_client_returning(
            {
                "input": "1 Infinite Loop",
                "components": [{"tag": "house_number", "value": "1"}],
                "tree": {"raw": "1 Infinite Loop", "roots": []},
                "debug": None,
            }
        ),
    )
    feature = InMemoryFeature(
        {
            "street_addr": "1 Infinite Loop",
            "___MAILWOMAN_OPERATION___": "parse",
            "___MAILWOMAN_ADDRESS_ATTR___": "street_addr",
            "___MAILWOMAN_SET_GEOMETRY___": "No",
        }
    )

    out_feature, port = transformer.process_feature(feature)
    assert port == OUTPUT_PORT
    assert out_feature.getAttribute("mailwoman_house_number") == "1"
    assert out_feature.getAttribute("___MAILWOMAN_OPERATION___") is None
    assert out_feature.getAttribute("___MAILWOMAN_ADDRESS_ATTR___") is None
    assert out_feature.getAttribute("___MAILWOMAN_SET_GEOMETRY___") is None


def test_missing_address_and_network_failure_route_to_rejected() -> None:
    def failing_opener(request: urllib.request.Request, timeout: float) -> Any:
        raise urllib.error.URLError("Connection refused")

    transformer = MailwomanTransformer(
        operation="geocode",
        client=MailwomanClient(opener=failing_opener),
    )

    missing_feat, missing_port = transformer.process_feature(InMemoryFeature({}))
    assert missing_port == REJECTED_PORT
    assert missing_feat.getAttribute("fme_rejection_code") == "MAILWOMAN_VALIDATION_ERROR"
    assert "missing or empty address attribute" in missing_feat.getAttribute("mailwoman_error")

    net_feat, net_port = transformer.process_feature(InMemoryFeature({"address": "1 Main St"}))
    assert net_port == REJECTED_PORT
    assert net_feat.getAttribute("fme_rejection_code") == "MAILWOMAN_TRANSPORT_ERROR"
    assert "Connection refused" in net_feat.getAttribute("mailwoman_error")


def test_pyoutput_subclass_integration_with_legacy_signature() -> None:
    emitted: list[InMemoryFeature] = []

    class LegacyFMECaller(MailwomanTransformer):
        def pyoutput(self, feature: Any) -> None:  # type: ignore[override]
            emitted.append(feature)

    caller = LegacyFMECaller(
        operation="parse",
        client=_client_returning(
            {"input": "5 Ave", "components": [{"tag": "street", "value": "5 Ave"}]}
        ),
    )
    caller.input(InMemoryFeature({"address": "5 Ave"}))
    caller.close()

    assert len(emitted) == 1
    assert emitted[0].getAttribute("mailwoman_street") == "5 Ave"
