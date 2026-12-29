# Mailwoman (`sister-software.mailwoman`)

This FME package contains:

- **`MailwomanGeocoder` transformer** — Connects FME Form and FME Flow to [Mailwoman](https://mailwoman.post), the offline address intelligence platform, to parse, geocode, reverse geocode, and standardize international addresses inside your own network.
- **`mailwoman_fme` Python package** — Pure-Python runtime using only the Python standard library (`urllib.request`, `json`) with zero external dependencies.

**Supported Python Versions:** 3.10+

## Usage

The `MailwomanGeocoder` can be used to:

- Parse unstructured international addresses into structured attributes (`mailwoman_house_number`, `mailwoman_street`, `mailwoman_locality`, `mailwoman_region`, `mailwoman_postcode`, `mailwoman_country`).
- Geocode addresses to WGS-84 (`LL84`) point geometries with resolution tier (`address_point`, `street`, `postcode`, `locality`, `region`, `country`) and epistemic status metadata.
- Reverse geocode point features or latitude/longitude attributes into containing administrative hierarchies.
- Standardize addresses against `national`, `usps-pub28`, `afnor-nf-z-10-011`, `din-5008`, or `upu-s42` postal profiles.
- Route validation, transport, HTTP, or unmatched-address errors cleanly to `<Rejected>` with standard `fme_rejection_code` and `fme_rejection_message` attributes.

To use `MailwomanGeocoder`, run a local or internal Mailwoman server (`http://localhost:9895` by default) via `mailwoman serve`, Docker, or Kubernetes.

### Why Mailwoman for FME pipelines

- **No per-lookup API bills:** Enrich millions of features across recurring FME Flow schedules and batch ETL jobs under one flat company license—never per-feature metering.
- **Keep enriched coordinates permanently:** Store resolved WGS-84 point geometries, parsed components, and standardized postal lines in PostGIS, Esri File Geodatabases, GeoPackage, or Snowflake with no 30-day coordinate delete clauses.
- **Private and air-gapped by design:** Run Mailwoman inside your VPC, on-premises cluster, or local workstation so citizen, parcel, and customer records never touch external geocoding APIs.

## Prerequisites

Start a Mailwoman HTTP server reachable from FME Form or FME Flow (default `http://localhost:9895`):

```bash
mailwoman serve --port 9895
```

Verify the server is healthy:

```bash
curl http://localhost:9895/health
```

## Installation

### FME Form (Desktop)

1. Install **Mailwoman** (`sister-software.mailwoman`) from FME Hub, or download `sister-software.mailwoman-0.1.0.fpkg` from [GitHub Releases](https://github.com/mailwoman/mailwoman-fme/releases).
2. Double-click the `.fpkg` file, or open FME Workbench and go to **Tools → FME Options → FME Packages → Install Package**.
3. Restart FME Workbench if prompted. Add **MailwomanGeocoder** to the canvas from the **Geocoders** category.

### FME Flow (Server)

1. Open the FME Flow Web UI and navigate to **Resources → Engine → Packages** (or **Files & Connections → FME Packages**).
2. Upload `sister-software.mailwoman-0.1.0.fpkg` so FME Flow installs `MailwomanGeocoder.fmx` and the bundled `mailwoman_fme` wheel onto each engine.
3. Point **Mailwoman API Base URL** to your internal Mailwoman service URL (for example, `http://mailwoman.internal:9895`) and optionally supply **API Key (`X-API-Key`)**.

## Quick Start in FME Workbench (Step-by-Step)

To open a pre-wired starter workspace directly in FME Workbench, download the companion [Mailwoman: Offline Address Geocoding](https://hub.safe.com/publishers/sister-software/templates/mailwoman-offline-address-geocoding) template from FME Hub (or `Mailwoman - Offline Address Geocoding.fmwt` from [GitHub Releases](https://github.com/mailwoman/mailwoman-fme/releases)). Or build from scratch:

1. **Step 1 — Add input features:** Add a **CSV** reader (or a **Creator** plus **AttributeCreator** setting an `address` attribute such as `1600 Pennsylvania Ave NW, Washington, DC 20500`).
2. **Step 2 — Connect `MailwomanGeocoder`:** Add **MailwomanGeocoder** from the **Geocoders** category and connect your input features to its `Input` port.
3. **Step 3 — Configure parameters:** Keep **Mailwoman API Base URL** at `http://localhost:9895`, choose **Operation** (`geocode`, `parse`, `reverse`, or `standardize`), set **Address Attribute** to your address field, and keep **Set Point Geometry (WGS84 / LL84)** enabled for `geocode`.
4. **Step 4 — Run and inspect:** Click **Run** and open **Visual Preview** on the `Output` port to inspect resolved `LL84` points and `mailwoman_*` attributes, and on `<Rejected>` to review any failed or unmatched rows.

## Transformer Parameters

| Parameter | Default | Description |
| --- | --- | --- |
| **Mailwoman API Base URL** | `http://localhost:9895` | Base URL of your local or internal Mailwoman server. |
| **API Key (`X-API-Key`)** | *(empty)* | Optional API key sent in the `X-API-Key` request header. |
| **Operation** | `geocode` | Operation to run: `geocode`, `parse`, `reverse`, or `standardize`. |
| **Address Attribute** | `address` | Input feature attribute holding the address (`geocode`, `parse`, `standardize`). |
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

You can call the client and transformer directly in Python scripts or unit tests without `fmeobjects` installed:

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

Sync the locked development environment with `uv` and run checks, unit tests, and `.fpkg` verification locally:

```bash
uv sync --frozen --group dev
uv run ruff check
uv run ruff format --check
uv run mypy
uv run bandit -c pyproject.toml -r src
uv run pytest -v
uv run python scripts/build_fpkg.py
uv run python scripts/build_fmwt.py
uv run fme-packager verify dist/sister-software.mailwoman-0.1.0.fpkg --json
uv run fme-packager summarize dist/sister-software.mailwoman-0.1.0.fpkg
```

`scripts/build_fpkg.py` validates `package.yml`, compiles a pure-Python wheel into `python/mailwoman_fme-0.1.0-py3-none-any.whl`, and bundles the FME Hub package into `dist/sister-software.mailwoman-0.1.0.fpkg`. `scripts/build_fmwt.py` assembles and validates the companion starter workspace template at `dist/Mailwoman - Offline Address Geocoding.fmwt`.

## Legal

This FME package (`mailwoman-fme`) is licensed under the **MIT License** — Copyright (c) 2026 Teffen Ellis. See [LICENSE](LICENSE).

**Third-party runtime dependencies:** None. The bundled `mailwoman_fme` wheel uses only the Python standard library.

The external Mailwoman server (`mailwoman`) is developed by Sister Software and dual-licensed under `AGPL-3.0-only` for open-source use or a commercial license for proprietary deployments. See [mailwoman.post/pricing](https://mailwoman.post/pricing) for details.
