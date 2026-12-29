# mailwoman-fme

Safe Software FME Hub package (`sister-software.mailwoman`) for [Mailwoman](https://mailwoman.post) — the offline address intelligence platform for parsing, geocoding, reverse geocoding, and standardization inside FME Form and FME Flow.

Enrich international address datasets inside your own network with no per-lookup fees, no 30-day coordinate delete clauses, and no customer records leaving your infrastructure. Connects to a local or internal Mailwoman server (`http://localhost:9895` by default) using only the Python standard library (`urllib.request`, `json`) with zero external runtime dependencies.

## Why Mailwoman for FME pipelines

- **No per-lookup API bills:** Parse, standardize, and geocode millions of features across recurring FME Flow schedules and batch ETL runs at one flat company license—never per-feature metering.
- **Keep enriched coordinates permanently:** Store resolved WGS-84 point geometries, parsed address fields, and standardized postal lines in PostGIS, Esri File Geodatabases, Snowflake, or internal warehouses with no vendor retention limits.
- **Private and air-gapped by design:** Run Mailwoman inside your VPC, on-premises cluster, or local workstation so citizen, parcel, and customer records never touch third-party geocoding APIs.

## Features

- **`MailwomanGeocoder` custom transformer** (`transformers/MailwomanGeocoder.fmx`): calls `POST /geocode`, `POST /parse`, `POST /reverse`, or `POST /standardize` on your Mailwoman server.
- **WGS-84 point geometry output**: writes `FMEPoint(lon, lat)` with coordinate system `LL84` when coordinates resolve and **Set Point Geometry** is enabled.
- **Structured `mailwoman_*` attributes**: populates parsed components, standardized address lines, resolution tier, and epistemic status on every passing feature.
- **`<Rejected>` error routing**: captures validation, transport, HTTP 4xx/5xx, and optional unmatched-address errors in `mailwoman_error`, `fme_rejection_code`, and `fme_rejection_message`, and routes failed features to the `<Rejected>` output port.
- **Offline testability**: uses a duck-typed `FMEFeatureProtocol` (`getAttribute`, `setAttribute`, `setGeometry`) so pipelines and unit tests run cleanly without proprietary `fmeobjects` installed.

## Prerequisites

Start a Mailwoman HTTP API instance reachable from FME Form or FME Flow (default `http://localhost:9895`):

```bash
mailwoman serve --port 9895
```

Verify the server is healthy:

```bash
curl http://localhost:9895/health
```

## Installation

### FME Form (Desktop)

1. Download `sister-software.mailwoman-0.1.0.fpkg` from the [GitHub Releases](https://github.com/mailwoman/mailwoman-fme/releases) page (or FME Hub once published).
2. Double-click the `.fpkg` file, or open FME Workbench and go to **Tools → FME Options → FME Packages → Install Package**.
3. Restart FME Workbench if prompted. Add **MailwomanGeocoder** to the canvas from the **Geocoders** category.

### FME Flow (Server)

1. Open the FME Flow Web UI and navigate to **Resources → Engine → Packages** (or **Files & Connections → FME Packages**).
2. Upload `sister-software.mailwoman-0.1.0.fpkg` so FME Flow installs `MailwomanGeocoder.fmx` and the bundled `mailwoman_fme` wheel onto each engine.
3. Point **Mailwoman API Base URL** to your internal Mailwoman service URL (for example, `http://mailwoman.internal:9895`) and optionally supply **API Key (`X-API-Key`)**.

## Transformer Parameters

| Parameter | Default | Description |
| --- | --- | --- |
| **Mailwoman API Base URL** | `http://localhost:9895` | Base URL of the self-hosted Mailwoman HTTP API. |
| **API Key (`X-API-Key`)** | *(empty)* | Optional API key sent in the `X-API-Key` request header. |
| **Operation** | `geocode` | Endpoint to call: `geocode`, `parse`, `reverse`, or `standardize`. |
| **Address Attribute** | `address` | Input feature attribute holding the postal address (`geocode`, `parse`, `standardize`). |
| **Latitude Attribute (reverse)** | `lat` | Input attribute holding WGS-84 latitude (`reverse`; falls back to point geometry if empty). |
| **Longitude Attribute (reverse)** | `lon` | Input attribute holding WGS-84 longitude (`reverse`; falls back to point geometry if empty). |
| **Country Hint Attribute** | *(empty)* | Optional ISO 3166-1 alpha-2 country hint attribute for `standardize`. |
| **Include Standardized Projection** | `Yes` | Requests `include_standardized: true` on `POST /geocode`. |
| **Postal Standard** | `national` | Postal formatting profile (`national`, `usps-pub28`, `afnor-nf-z-10-011`, `din-5008`, `upu-s42`). |
| **Set Point Geometry (WGS84 / LL84)** | `Yes` | Replaces feature geometry with an `FMEPoint(lon, lat)` in `LL84` when coordinates resolve. |
| **Reject Unmatched Features** | `No` | Routes `unmatched` geocode results or empty reverse hierarchies to `<Rejected>`. |
| **Request Timeout (seconds)** | `15.0` | Bounded HTTP socket timeout (`0.1` to `300.0` seconds). |

## Output Attributes

| Attribute | Description |
| --- | --- |
| `mailwoman_lat` | Resolved WGS-84 latitude (`float`). |
| `mailwoman_lon` | Resolved WGS-84 longitude (`float`). |
| `mailwoman_resolution_tier` | Mailwoman resolution tier (`address_point`, `interpolated`, `street`, `postcode`, `locality`, `region`, `country`, `unmatched`, or deepest reverse placetype). |
| `mailwoman_epistemic_status` | Mailwoman epistemic status (`designated`, `observed`, `derived`, or reverse `containment`). |
| `mailwoman_standardized` | Single-line standardized postal address (or formatted reverse hierarchy). |
| `mailwoman_house_number` | Parsed or standardized house number. |
| `mailwoman_street` | Parsed or standardized street name. |
| `mailwoman_locality` | Parsed, standardized, or reverse-geocoded locality. |
| `mailwoman_region` | Parsed, standardized, or reverse-geocoded region/state. |
| `mailwoman_postcode` | Parsed or standardized postal code. |
| `mailwoman_country` | ISO 3166-1 alpha-2 country code or parsed country span. |
| `mailwoman_error` | Error message on `<Rejected>` features (empty string on `Output` features). |

Rejected features also receive standard FME rejection attributes (`fme_rejection_code` and `fme_rejection_message`).

## Python API Usage

You can call the client and transformer directly in Python scripts or unit tests without FME installed:

```python
from mailwoman_fme import InMemoryFeature, MailwomanClient, MailwomanTransformer

client = MailwomanClient("http://localhost:9895", timeout=10.0)
print(client.health())

transformer = MailwomanTransformer(
    base_url="http://localhost:9895",
    operation="geocode",
    address_attribute="raw_address",
)
feature = InMemoryFeature({"raw_address": "1600 Pennsylvania Ave NW, Washington, DC 20500"})
processed, port = transformer.process_feature(feature)
print(port, processed.getAttribute("mailwoman_lat"), processed.getAttribute("mailwoman_lon"))
```

## Development and Building `.fpkg`

Sync the locked development environment with `uv` and run linting, formatting, strict type checking, security scanning, unit tests, and `.fpkg` packaging locally:

```bash
uv sync --frozen --group dev
uv run ruff check
uv run ruff format --check
uv run mypy
uv run bandit -c pyproject.toml -r src
uv run pytest -v
uv run python scripts/build_fpkg.py
uv run fme-packager verify dist/sister-software.mailwoman-0.1.0.fpkg --json
uv run fme-packager summarize dist/sister-software.mailwoman-0.1.0.fpkg
```

`scripts/build_fpkg.py` validates `package.yml`, compiles a pure-Python wheel into `python/mailwoman_fme-0.1.0-py3-none-any.whl`, and bundles the FME Hub package into `dist/sister-software.mailwoman-0.1.0.fpkg`.

## License

MIT License — Copyright (c) 2026 Teffen Ellis. See [LICENSE](LICENSE).
