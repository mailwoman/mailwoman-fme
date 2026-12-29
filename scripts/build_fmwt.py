#!/usr/bin/env python3
"""Build and validate the Mailwoman FME Hub starter workspace template (.fmwt)."""

from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
import re
import shutil
import struct
import sys
import uuid
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
DETERMINISTIC_ZIP_TIME = (2026, 1, 1, 0, 0, 0)
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

TITLE = "Mailwoman: Offline Address Geocoding"
BASE_NAME = "Mailwoman - Offline Address Geocoding"
FMW_FILENAME = f"{BASE_NAME}.fmw"
FMWT_FILENAME = f"{BASE_NAME}.fmwt"
CATEGORY = "Integrations"

ALLOWED_FME_HUB_CATEGORIES = frozenset(
    {
        "3D",
        "Attributes",
        "Calculated Values",
        "Cartography and Reports",
        "Coordinates",
        "Database",
        "Data Quality",
        "Filters and Joins",
        "Format Specific",
        "Geometries",
        "Integrations",
        "Point Clouds",
        "Rasters",
        "Spatial Analysis",
        "Strings",
        "Web",
        "Workflows",
    }
)

FME_BUILD_NUM = "24187"
LAST_SAVE_BUILD = "FME(R) 2024.0.0.0 (20240304 - Build 24187 - LINUX64)"
DEFAULT_SAVE_DATE = "2026-12-29T00:00:00"

DOC_GUID = str(
    uuid.uuid5(
        uuid.NAMESPACE_URL,
        "https://github.com/mailwoman/mailwoman-fme/template/offline-address-geocoding",
    )
)
PRIOR_GUID = str(
    uuid.uuid5(
        uuid.NAMESPACE_URL,
        "https://github.com/mailwoman/mailwoman-fme/template/offline-address-geocoding/v0",
    )
)
LOG_OUT_UUID = f"LogGeocoded_{uuid.uuid5(uuid.NAMESPACE_URL, 'mailwoman-fme/log-geocoded').hex}"
LOG_REJ_UUID = f"LogRejected_{uuid.uuid5(uuid.NAMESPACE_URL, 'mailwoman-fme/log-rejected').hex}"

DESCRIPTION_MD = """## Purpose & Objectives

This starter workspace demonstrates offline address geocoding, parsing, reverse geocoding, and postal standardization using the **Mailwoman** (`sister-software.mailwoman`) FME package.

Every lookup runs against your local or internal Mailwoman server (`http://localhost:9895` by default) with no external geocoding API calls, no per-lookup billing, and full rights to store enriched coordinates permanently.

## Key Transformers

- **Creator** and **AttributeCreator**: Generate a sample feature carrying the published `SAMPLE_ADDRESS` parameter so you can test the workflow immediately with zero input files.
- **MailwomanGeocoder** (`sister-software.mailwoman`): Calls your local Mailwoman HTTP server to parse, geocode, reverse geocode, or standardize the input feature, attaching `LL84` point geometry and `mailwoman_*` attributes.
- **Logger** (`LogGeocoded` and `LogRejected`): Record enriched features from the `Output` port and any failed or unmatched rows from `<Rejected>`.

## Published Parameters

- **Mailwoman API Base URL** (`MAILWOMAN_BASE_URL`): Base URL of your Mailwoman server (default `http://localhost:9895`).
- **Operation** (`MAILWOMAN_OPERATION`): Choose `geocode`, `parse`, `reverse`, or `standardize` (default `geocode`).
- **Sample Address** (`SAMPLE_ADDRESS`): Sample street address to process (default `1600 Pennsylvania Ave NW, Washington, DC 20500`).
- **Postal Standard** (`MAILWOMAN_POSTAL_STANDARD`): Postal formatting profile (`national`, `usps-pub28`, `afnor-nf-z-10-011`, `din-5008`, or `upu-s42`).
- **API Key** (`MAILWOMAN_API_KEY`): Optional `X-API-Key` header value for protected internal deployments.

## Prerequisites

1. Install the **Mailwoman** (`sister-software.mailwoman`) package from FME Hub.
2. Start a Mailwoman server reachable from FME Form or FME Flow (`mailwoman serve --port 9895`).

## Customization

Replace the **1. Input Address** bookmark with any FME reader (CSV, Excel, PostGIS, Esri File Geodatabase, GeoPackage, or Snowflake), update **Address Attribute** on `MailwomanGeocoder` to match your address column, and replace the **Logger** transformers with your target writer.

## Additional Resources

- [Mailwoman documentation](https://mailwoman.post)
- [Mailwoman FME package repository](https://github.com/mailwoman/mailwoman-fme)
"""

DESCRIPTION_HTML = """<h2 id="purpose-objectives">Purpose &amp; Objectives</h2>
<p>This starter workspace demonstrates offline address geocoding, parsing, reverse geocoding, and postal standardization using the <strong>Mailwoman</strong> (<code>sister-software.mailwoman</code>) FME package.</p>
<p>Every lookup runs against your local or internal Mailwoman server (<code>http://localhost:9895</code> by default) with no external geocoding API calls, no per-lookup billing, and full rights to store enriched coordinates permanently.</p>
<h2 id="key-transformers">Key Transformers</h2>
<ul>
<li><strong>Creator</strong> and <strong>AttributeCreator</strong>: Generate a sample feature carrying the published <code>SAMPLE_ADDRESS</code> parameter so you can test the workflow immediately with zero input files.</li>
<li><strong>MailwomanGeocoder</strong> (<code>sister-software.mailwoman</code>): Calls your local Mailwoman HTTP server to parse, geocode, reverse geocode, or standardize the input feature, attaching <code>LL84</code> point geometry and <code>mailwoman_*</code> attributes.</li>
<li><strong>Logger</strong> (<code>LogGeocoded</code> and <code>LogRejected</code>): Record enriched features from the <code>Output</code> port and any failed or unmatched rows from <code>&lt;Rejected&gt;</code>.</li>
</ul>
<h2 id="published-parameters">Published Parameters</h2>
<ul>
<li><strong>Mailwoman API Base URL</strong> (<code>MAILWOMAN_BASE_URL</code>): Base URL of your Mailwoman server (default <code>http://localhost:9895</code>).</li>
<li><strong>Operation</strong> (<code>MAILWOMAN_OPERATION</code>): Choose <code>geocode</code>, <code>parse</code>, <code>reverse</code>, or <code>standardize</code> (default <code>geocode</code>).</li>
<li><strong>Sample Address</strong> (<code>SAMPLE_ADDRESS</code>): Sample street address to process (default <code>1600 Pennsylvania Ave NW, Washington, DC 20500</code>).</li>
<li><strong>Postal Standard</strong> (<code>MAILWOMAN_POSTAL_STANDARD</code>): Postal formatting profile (<code>national</code>, <code>usps-pub28</code>, <code>afnor-nf-z-10-011</code>, <code>din-5008</code>, or <code>upu-s42</code>).</li>
<li><strong>API Key</strong> (<code>MAILWOMAN_API_KEY</code>): Optional <code>X-API-Key</code> header value for protected internal deployments.</li>
</ul>
<h2 id="prerequisites">Prerequisites</h2>
<ol>
<li>Install the <strong>Mailwoman</strong> (<code>sister-software.mailwoman</code>) package from FME Hub.</li>
<li>Start a Mailwoman server reachable from FME Form or FME Flow (<code>mailwoman serve --port 9895</code>).</li>
</ol>
<h2 id="customization">Customization</h2>
<p>Replace the <strong>1. Input Address</strong> bookmark with any FME reader (CSV, Excel, PostGIS, Esri File Geodatabase, GeoPackage, or Snowflake), update <strong>Address Attribute</strong> on <code>MailwomanGeocoder</code> to match your address column, and replace the <strong>Logger</strong> transformers with your target writer.</p>
<h2 id="additional-resources">Additional Resources</h2>
<ul>
<li><a href="https://mailwoman.post">Mailwoman documentation</a></li>
<li><a href="https://github.com/mailwoman/mailwoman-fme">Mailwoman FME package repository</a></li>
</ul>"""

USAGE_MD = """## Running the Workspace - Step-by-Step

### Step 1: Start Mailwoman
Start a local or internal Mailwoman HTTP server (`mailwoman serve --port 9895`) and confirm `http://localhost:9895/health` responds.

### Step 2: Open and install the package
Open this template in FME Workbench 2023.0 or newer. When prompted, install the **Mailwoman** (`sister-software.mailwoman`) package from FME Hub.

### Step 3: Run with parameters
Click **Run**, confirm **Mailwoman API Base URL** (`http://localhost:9895`), **Operation** (`geocode`), and **Sample Address**, then run the workspace.

### Step 4: Inspect the result
Open **Visual Preview** on `MailwomanGeocoder`'s `Output` port or `LogGeocoded` to inspect the resolved `LL84` point geometry and `mailwoman_*` attributes. Check `LogRejected` if any feature is routed to `<Rejected>`.
"""

USAGE_HTML = """<h2 id="running-the-workspace-step-by-step">Running the Workspace - Step-by-Step</h2>
<h3 id="step-1-start-mailwoman">Step 1: Start Mailwoman</h3>
<p>Start a local or internal Mailwoman HTTP server (<code>mailwoman serve --port 9895</code>) and confirm <code>http://localhost:9895/health</code> responds.</p>
<h3 id="step-2-open-and-install-the-package">Step 2: Open and install the package</h3>
<p>Open this template in FME Workbench 2023.0 or newer. When prompted, install the <strong>Mailwoman</strong> (<code>sister-software.mailwoman</code>) package from FME Hub.</p>
<h3 id="step-3-run-with-parameters">Step 3: Run with parameters</h3>
<p>Click <strong>Run</strong>, confirm <strong>Mailwoman API Base URL</strong> (<code>http://localhost:9895</code>), <strong>Operation</strong> (<code>geocode</code>), and <strong>Sample Address</strong>, then run the workspace.</p>
<h3 id="step-4-inspect-the-result">Step 4: Inspect the result</h3>
<p>Open <strong>Visual Preview</strong> on <code>MailwomanGeocoder</code>'s <code>Output</code> port or <code>LogGeocoded</code> to inspect the resolved <code>LL84</code> point geometry and <code>mailwoman_*</code> attributes. Check <code>LogRejected</code> if any feature is routed to <code>&lt;Rejected&gt;</code>.</p>"""

HISTORY_ENTRY = (
    "2026-12-29,Teffen<space>Ellis<space><openparen>Sister<space>Software<closeparen>,"
    "Initial<space>MailwomanGeocoder<space>starter<space>template."
)


def _xml_attr(value: str) -> str:
    escaped = html.escape(value, quote=True)
    return escaped.replace("\r\n", "\n").replace("\n", "&#10;").replace("&#x27;", "&apos;")


def _xml_text(value: str) -> str:
    return html.escape(value, quote=True).replace("&#x27;", "&apos;")


def _qt_comment_html(title: str, body: str) -> str:
    return (
        '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.0//EN" "http://www.w3.org/TR/REC-html40/strict.dtd">\n'
        '<html><head><meta name="qrichtext" content="1" /><meta charset="utf-8" />'
        '<style type="text/css">\np, li { white-space: pre-wrap; }\n</style></head>'
        "<body style=\" font-family:'Segoe UI'; font-size:9pt; font-weight:400; font-style:normal;\">\n"
        f'<p style=" margin-top:0px; margin-bottom:4px; margin-left:0px; margin-right:0px;">'
        f'<span style=" font-weight:700;">{html.escape(title)}</span></p>\n'
        f'<p style=" margin-top:0px; margin-bottom:0px; margin-left:0px; margin-right:0px;">'
        f"{html.escape(body)}</p></body></html>"
    )


def _validate_png_bytes(data: bytes, source: str) -> tuple[int, int]:
    if len(data) < 24 or not data.startswith(PNG_SIGNATURE) or data[12:16] != b"IHDR":
        raise ValueError(f"{source} is not a valid PNG image")
    width, height = struct.unpack(">II", data[16:24])
    if width == 0 or height == 0:
        raise ValueError(f"{source} has invalid PNG dimensions {width}x{height}")
    return width, height


def _load_package_identity(repo_root: Path) -> tuple[str, str, str, int]:
    manifest_path = repo_root / "package.yml"
    manifest: dict[str, Any] = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    publisher_uid = str(manifest["publisher_uid"])
    uid = str(manifest["uid"])
    version = str(manifest["version"])
    transformers = manifest["package_content"]["transformers"]
    tx_entry = next(t for t in transformers if t["name"] == "MailwomanGeocoder")
    tx_version = int(tx_entry["version"])
    package_name = f"{publisher_uid}.{uid}"
    transformer_type = f"{package_name}.MailwomanGeocoder"
    return package_name, version, transformer_type, tx_version


def _build_user_parameters_form_b64() -> str:
    form = {
        "parameters": [
            {
                "name": "MAILWOMAN_BASE_URL",
                "prompt": "Mailwoman API Base URL",
                "showPrompt": True,
                "valueType": "string",
                "required": True,
                "defaultValue": "http://localhost:9895",
                "supportedValueTypes": ["globalParameter"],
                "type": "text",
                "editor": "plaintext",
                "showEditButton": False,
            },
            {
                "name": "MAILWOMAN_OPERATION",
                "prompt": "Operation",
                "showPrompt": True,
                "valueType": "string",
                "required": True,
                "defaultValue": "geocode",
                "supportedValueTypes": ["globalParameter"],
                "choiceSettings": {
                    "sort": "userOrder",
                    "choices": [
                        {"display": "geocode", "value": "geocode"},
                        {"display": "parse", "value": "parse"},
                        {"display": "reverse", "value": "reverse"},
                        {"display": "standardize", "value": "standardize"},
                    ],
                    "choiceSet": "userDefined",
                },
                "type": "dropdown",
            },
            {
                "name": "SAMPLE_ADDRESS",
                "prompt": "Sample Address",
                "showPrompt": True,
                "valueType": "string",
                "required": True,
                "defaultValue": "1600 Pennsylvania Ave NW, Washington, DC 20500",
                "supportedValueTypes": ["globalParameter"],
                "type": "text",
                "editor": "plaintext",
                "showEditButton": False,
            },
            {
                "name": "MAILWOMAN_POSTAL_STANDARD",
                "prompt": "Postal Standard",
                "showPrompt": True,
                "valueType": "string",
                "required": True,
                "defaultValue": "national",
                "supportedValueTypes": ["globalParameter"],
                "choiceSettings": {
                    "sort": "userOrder",
                    "choices": [
                        {"display": "national", "value": "national"},
                        {"display": "usps-pub28", "value": "usps-pub28"},
                        {"display": "afnor-nf-z-10-011", "value": "afnor-nf-z-10-011"},
                        {"display": "din-5008", "value": "din-5008"},
                        {"display": "upu-s42", "value": "upu-s42"},
                    ],
                    "choiceSet": "userDefined",
                },
                "type": "dropdown",
            },
            {
                "name": "MAILWOMAN_API_KEY",
                "prompt": "API Key (X-API-Key, optional)",
                "showPrompt": True,
                "valueType": "string",
                "required": False,
                "defaultValue": "",
                "supportedValueTypes": ["globalParameter"],
                "type": "text",
                "editor": "plaintext",
                "showEditButton": False,
            },
        ]
    }
    raw = json.dumps(form, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(raw).decode("ascii")


def build_fmw(
    preview_png: bytes,
    *,
    package_name: str,
    package_version: str,
    transformer_type: str,
    transformer_version: int,
    save_date: str = DEFAULT_SAVE_DATE,
) -> str:
    """Generate the FME 2024+ workspace (.fmw) text for the starter template."""
    preview_b64 = base64.b64encode(preview_png).decode("ascii")
    form_b64 = _build_user_parameters_form_b64()

    c1_html = _qt_comment_html(
        "Step 1: Input Address",
        "Generates one sample feature with the published SAMPLE_ADDRESS parameter. "
        "Replace this bookmark with a CSV, Excel, PostGIS, or GeoPackage reader for batch geocoding.",
    )
    c2_html = _qt_comment_html(
        "Step 2: Offline Geocode & Standardize",
        f"Calls your local Mailwoman server (mailwoman serve --port 9895) via {transformer_type}. "
        "Outputs LL84 point geometry and mailwoman_* attributes.",
    )
    c3_html = _qt_comment_html(
        "Step 3: Inspect Results",
        "Logs enriched features from Output and any failed or unmatched rows from <Rejected>. "
        "Replace with a GeoPackage, PostGIS, or Shapefile writer to persist results.",
    )

    mw_attrs = [
        "_creation_instance",
        "address",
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
    ]
    mw_out_attr_xml = "\n".join(
        f'#!     <XFORM_ATTR ATTR_NAME="{a}" IS_USER_CREATED="false" FEAT_INDEX="0" />' for a in mw_attrs
    )
    mw_rej_attr_xml = "\n".join(
        f'#!     <XFORM_ATTR ATTR_NAME="{a}" IS_USER_CREATED="false" FEAT_INDEX="1" />'
        for a in [*mw_attrs, "fme_rejection_code", "fme_rejection_message"]
    )
    log_ok_attr_xml = "\n".join(
        f'#!     <XFORM_ATTR ATTR_NAME="{a}" IS_USER_CREATED="false" FEAT_INDEX="0" />' for a in mw_attrs
    )
    log_rej_attr_xml = "\n".join(
        f'#!     <XFORM_ATTR ATTR_NAME="{a}" IS_USER_CREATED="false" FEAT_INDEX="0" />'
        for a in [*mw_attrs, "fme_rejection_code", "fme_rejection_message"]
    )

    gui_base_url = "GUI TEXT MAILWOMAN_BASE_URL Mailwoman API Base URL:"
    gui_op = "GUI CHOICE MAILWOMAN_OPERATION geocode%parse%reverse%standardize Operation:"
    gui_addr = "GUI TEXT SAMPLE_ADDRESS Sample Address:"
    gui_std = (
        "GUI CHOICE MAILWOMAN_POSTAL_STANDARD national%usps-pub28%afnor-nf-z-10-011%din-5008%upu-s42 Postal Standard:"
    )
    gui_key = "GUI OPTIONAL TEXT MAILWOMAN_API_KEY API Key (X-API-Key, optional):"

    return f"""#! <?xml version="1.0" encoding="UTF-8" ?>
#! <WORKSPACE
#    Command line to run this workspace:
#        fme "{FMW_FILENAME}"
#          --MAILWOMAN_BASE_URL "http://localhost:9895"
#          --MAILWOMAN_OPERATION "geocode"
#          --SAMPLE_ADDRESS "1600 Pennsylvania Ave NW, Washington, DC 20500"
#          --MAILWOMAN_POSTAL_STANDARD "national"
#          --MAILWOMAN_API_KEY ""
#          --FME_LAUNCH_VIEWER_APP "NO"
#
#!   A0_PREVIEW_IMAGE="data:image/png;base64,{preview_b64}"
#!   ARCGIS_COMPATIBILITY="ARCGIS_AUTO"
#!   ATTR_TYPE_ENCODING="SDF"
#!   BEGIN_PYTHON=""
#!   BEGIN_PYTHON_DATA_CACHING="No"
#!   BEGIN_TCL=""
#!   CATEGORY="{CATEGORY}"
#!   DATA_CACHING_LIMIT="0"
#!   DESCRIPTION="{_xml_attr(DESCRIPTION_HTML)}"
#!   DESTINATION="NONE"
#!   DESTINATION_ROUTING_FILE=""
#!   DOC_EXTENTS="3650 1050"
#!   DOC_TOP_LEFT="0 -1000"
#!   ENABLE_DATA_CACHING="Yes"
#!   ENABLE_FEATURE_COUNTING="Yes"
#!   ENABLE_PERFORMANCE_PROFILING="No"
#!   END_PYTHON=""
#!   END_PYTHON_DATA_CACHING="No"
#!   END_TCL=""
#!   EXPLICIT_BOOKMARK_ORDER="false"
#!   FME_BUILD_NUM="{FME_BUILD_NUM}"
#!   FME_BULK_MODE_THRESHOLD="2000"
#!   FME_DOCUMENT_GUID="{DOC_GUID}"
#!   FME_DOCUMENT_PRIORGUID="{PRIOR_GUID}"
#!   FME_GEOMETRY_HANDLING="Enhanced"
#!   FME_IMPLICIT_CSMAP_REPROJECTION_MODE="Auto"
#!   FME_NAMES_ENCODING="UTF-8"
#!   FME_REPROJECTION_ENGINE="FME"
#!   FME_SERVER_SERVICES=""
#!   FME_STROKE_MAX_DEVIATION="0"
#!   HISTORY="{_xml_attr(HISTORY_ENTRY)}"
#!   IGNORE_READER_FAILURE="No"
#!   LAST_SAVE_BUILD="{LAST_SAVE_BUILD}"
#!   LAST_SAVE_DATE="{save_date}"
#!   LOG_FILE=""
#!   LOG_MAX_RECORDED_FEATURES="200"
#!   MARKDOWN_DESCRIPTION="{_xml_attr(DESCRIPTION_MD)}"
#!   MARKDOWN_USAGE="{_xml_attr(USAGE_MD)}"
#!   MAX_LOG_FEATURES="200"
#!   MULTI_WRITER_DATASET_ORDER="BY_ID"
#!   PASSWORD=""
#!   PROMPT_FOR_PARAMS="Yes"
#!   PYTHON_COMPATIBILITY="312"
#!   REDIRECT_TERMINATORS="NONE"
#!   SAVE_ON_PROMPT_AND_RUN="Yes"
#!   SHOW_ANNOTATIONS="true"
#!   SHOW_INFO_NODES="true"
#!   SOURCE="NONE"
#!   SOURCE_ROUTING_FILE=""
#!   STOP_AT_BREAKPOINTS="No"
#!   TERMINATE_REJECTED="NO"
#!   TITLE="{_xml_attr(TITLE)}"
#!   USAGE="{_xml_attr(USAGE_HTML)}"
#!   USE_MARKDOWN="YES"
#!   VIEW_POSITION="-100 100"
#!   WARN_INVALID_XFORM_PARAM="Yes"
#!   WORKSPACE_VERSION="1"
#! >
#! <DATASETS>
#! </DATASETS>
#! <DATA_TYPES>
#! </DATA_TYPES>
#! <GEOM_TYPES>
#! </GEOM_TYPES>
#! <FEATURE_TYPES>
#! </FEATURE_TYPES>
#! <FMESERVER>
#! <DEPENDENCIES>
#! <PACKAGES>
#! <PACKAGE
#!   NAME="{package_name}"
#!   VERSION="{package_version}"
#! />
#! </PACKAGES>
#! </DEPENDENCIES>
#! </FMESERVER>
#! <GLOBAL_PARAMETERS>
#! <GLOBAL_PARAMETER
#!   GUI_LINE="{_xml_attr(gui_base_url)}"
#!   DEFAULT_VALUE="http://localhost:9895"
#!   IS_STAND_ALONE="true"
#! />
#! <GLOBAL_PARAMETER
#!   GUI_LINE="{_xml_attr(gui_op)}"
#!   DEFAULT_VALUE="geocode"
#!   IS_STAND_ALONE="true"
#! />
#! <GLOBAL_PARAMETER
#!   GUI_LINE="{_xml_attr(gui_addr)}"
#!   DEFAULT_VALUE="1600 Pennsylvania Ave NW, Washington, DC 20500"
#!   IS_STAND_ALONE="true"
#! />
#! <GLOBAL_PARAMETER
#!   GUI_LINE="{_xml_attr(gui_std)}"
#!   DEFAULT_VALUE="national"
#!   IS_STAND_ALONE="true"
#! />
#! <GLOBAL_PARAMETER
#!   GUI_LINE="{_xml_attr(gui_key)}"
#!   DEFAULT_VALUE=""
#!   IS_STAND_ALONE="true"
#! />
#! </GLOBAL_PARAMETERS>
#! <USER_PARAMETERS
#!   FORM="{form_b64}"
#! >
#! <PARAMETER_INFO>
#!     <INFO NAME="MAILWOMAN_BASE_URL"
#!   DEFAULT_VALUE="http://localhost:9895"
#!   SCOPE="STAND_ALONE"
#!   GENERATED_GUI_LINE="true"
#!   GUI_LINE="{_xml_attr(gui_base_url)}"
#! />
#!     <INFO NAME="MAILWOMAN_OPERATION"
#!   DEFAULT_VALUE="geocode"
#!   SCOPE="STAND_ALONE"
#!   GENERATED_GUI_LINE="true"
#!   GUI_LINE="{_xml_attr(gui_op)}"
#! />
#!     <INFO NAME="SAMPLE_ADDRESS"
#!   DEFAULT_VALUE="1600 Pennsylvania Ave NW, Washington, DC 20500"
#!   SCOPE="STAND_ALONE"
#!   GENERATED_GUI_LINE="true"
#!   GUI_LINE="{_xml_attr(gui_addr)}"
#! />
#!     <INFO NAME="MAILWOMAN_POSTAL_STANDARD"
#!   DEFAULT_VALUE="national"
#!   SCOPE="STAND_ALONE"
#!   GENERATED_GUI_LINE="true"
#!   GUI_LINE="{_xml_attr(gui_std)}"
#! />
#!     <INFO NAME="MAILWOMAN_API_KEY"
#!   DEFAULT_VALUE=""
#!   SCOPE="STAND_ALONE"
#!   GENERATED_GUI_LINE="true"
#!   GUI_LINE="{_xml_attr(gui_key)}"
#! />
#! </PARAMETER_INFO>
#! </USER_PARAMETERS>
#! <COMMENTS>
#! <COMMENT
#!   IDENTIFIER="11"
#!   COMMENT_VALUE="{_xml_attr(c1_html)}"
#!   POSITION="100 -560"
#!   TOP_LEFT="100 -560"
#!   BOTTOM_RIGHT="1100 -780"
#!   BOUNDING_RECT="100 -560 1000 220"
#!   ORDER="500000000000011"
#!   FOLLOW_ANCHOR="false"
#!   INFO_NODE="false"
#!   CUSTOM_USER_COLOR="true"
#!   UUID="{{11111111-2222-4333-8444-555555555501}}"
#!   COLOUR="0.23137254901960785,0.50980392156862742,0.96470588235294119,0.25"
#!   SIZE_POLICY="10"
#!   ANCHORED_NODE="0"
#! />
#! <COMMENT
#!   IDENTIFIER="12"
#!   COMMENT_VALUE="{_xml_attr(c2_html)}"
#!   POSITION="1340 -560"
#!   TOP_LEFT="1340 -560"
#!   BOTTOM_RIGHT="2180 -780"
#!   BOUNDING_RECT="1340 -560 840 220"
#!   ORDER="500000000000012"
#!   FOLLOW_ANCHOR="false"
#!   INFO_NODE="false"
#!   CUSTOM_USER_COLOR="true"
#!   UUID="{{11111111-2222-4333-8444-555555555502}}"
#!   COLOUR="0.85882352941176465,0.15294117647058825,0.46666666666666667,0.25"
#!   SIZE_POLICY="10"
#!   ANCHORED_NODE="0"
#! />
#! <COMMENT
#!   IDENTIFIER="13"
#!   COMMENT_VALUE="{_xml_attr(c3_html)}"
#!   POSITION="2440 -660"
#!   TOP_LEFT="2440 -660"
#!   BOTTOM_RIGHT="3320 -880"
#!   BOUNDING_RECT="2440 -660 880 220"
#!   ORDER="500000000000013"
#!   FOLLOW_ANCHOR="false"
#!   INFO_NODE="false"
#!   CUSTOM_USER_COLOR="true"
#!   UUID="{{11111111-2222-4333-8444-555555555503}}"
#!   COLOUR="0.062745098039215685,0.72549019607843135,0.50588235294117645,0.25"
#!   SIZE_POLICY="10"
#!   ANCHORED_NODE="0"
#! />
#! </COMMENTS>
#! <CONSTANTS>
#! </CONSTANTS>
#! <BOOKMARKS>
#! <BOOKMARK
#!   IDENTIFIER="21"
#!   NAME="1. Input Address"
#!   DESCRIPTION=""
#!   TOP_LEFT="40 -40"
#!   ORDER="500000000000021"
#!   PALETTE_COLOR=""
#!   BOTTOM_RIGHT="1180 -840"
#!   BOUNDING_RECT="40 -40 1140 800"
#!   STICKY="true"
#!   COLOUR="0.23137254901960785,0.50980392156862742,0.96470588235294119,0.5"
#!   CONTENTS="2 3 11 "
#! >
#! </BOOKMARK>
#! <BOOKMARK
#!   IDENTIFIER="22"
#!   NAME="2. Offline Geocode &amp; Standardize (Mailwoman)"
#!   DESCRIPTION=""
#!   TOP_LEFT="1280 -40"
#!   ORDER="500000000000022"
#!   PALETTE_COLOR=""
#!   BOTTOM_RIGHT="2260 -840"
#!   BOUNDING_RECT="1280 -40 980 800"
#!   STICKY="true"
#!   COLOUR="0.85882352941176465,0.15294117647058825,0.46666666666666667,0.5"
#!   CONTENTS="4 12 "
#! >
#! </BOOKMARK>
#! <BOOKMARK
#!   IDENTIFIER="23"
#!   NAME="3. Inspect &amp; Log Results"
#!   DESCRIPTION=""
#!   TOP_LEFT="2360 -40"
#!   ORDER="500000000000023"
#!   PALETTE_COLOR=""
#!   BOTTOM_RIGHT="3420 -940"
#!   BOUNDING_RECT="2360 -40 1060 900"
#!   STICKY="true"
#!   COLOUR="0.062745098039215685,0.72549019607843135,0.50588235294117645,0.5"
#!   CONTENTS="5 6 13 "
#! >
#! </BOOKMARK>
#! </BOOKMARKS>
#! <TRANSFORMERS>
#! <TRANSFORMER
#!   IDENTIFIER="2"
#!   TYPE="Creator"
#!   VERSION="6"
#!   POSITION="100 -240"
#!   BOUNDING_RECT="100 -240 436 65"
#!   ORDER="500000000000002"
#!   PARMS_EDITED="false"
#!   ENABLED="true"
#!   LAST_PARM_EDIT="{FME_BUILD_NUM}"
#! >
#!     <OUTPUT_FEAT NAME="CREATED"/>
#!     <FEAT_COLLAPSED COLLAPSED="0"/>
#!     <XFORM_ATTR ATTR_NAME="_creation_instance" IS_USER_CREATED="false" FEAT_INDEX="0" />
#!     <XFORM_PARM PARM_NAME="ATEND" PARM_VALUE="no"/>
#!     <XFORM_PARM PARM_NAME="COORDS" PARM_VALUE="&lt;Unused&gt;"/>
#!     <XFORM_PARM PARM_NAME="COORDSYS" PARM_VALUE=""/>
#!     <XFORM_PARM PARM_NAME="CRE_ATTR" PARM_VALUE="_creation_instance"/>
#!     <XFORM_PARM PARM_NAME="GEOM" PARM_VALUE="&lt;lt&gt;?xml&lt;space&gt;version=&lt;quote&gt;1.0&lt;quote&gt;&lt;space&gt;encoding=&lt;quote&gt;US_ASCII&lt;quote&gt;&lt;space&gt;standalone=&lt;quote&gt;no&lt;quote&gt;&lt;space&gt;?&lt;gt&gt;&lt;lt&gt;geometry&lt;space&gt;dimension=&lt;quote&gt;2&lt;quote&gt;&lt;gt&gt;&lt;lt&gt;null&lt;solidus&gt;&lt;gt&gt;&lt;lt&gt;&lt;solidus&gt;geometry&lt;gt&gt;"/>
#!     <XFORM_PARM PARM_NAME="GEOMTYPE" PARM_VALUE="Geometry Object"/>
#!     <XFORM_PARM PARM_NAME="NUM" PARM_VALUE="1"/>
#!     <XFORM_PARM PARM_NAME="OAN_GROUP" PARM_VALUE=""/>
#!     <XFORM_PARM PARM_NAME="PARAMETERS_GROUP" PARM_VALUE=""/>
#!     <XFORM_PARM PARM_NAME="TRANSFORMER_GROUP" PARM_VALUE=""/>
#!     <XFORM_PARM PARM_NAME="XFORMER_NAME" PARM_VALUE="Creator"/>
#! </TRANSFORMER>
#! <TRANSFORMER
#!   IDENTIFIER="3"
#!   TYPE="AttributeCreator"
#!   VERSION="9"
#!   POSITION="660 -240"
#!   BOUNDING_RECT="660 -240 454 71"
#!   ORDER="500000000000003"
#!   PARMS_EDITED="true"
#!   ENABLED="true"
#!   LAST_PARM_EDIT="{FME_BUILD_NUM}"
#! >
#!     <OUTPUT_FEAT NAME="OUTPUT"/>
#!     <FEAT_COLLAPSED COLLAPSED="0"/>
#!     <XFORM_ATTR ATTR_NAME="_creation_instance" IS_USER_CREATED="false" FEAT_INDEX="0" />
#!     <XFORM_ATTR ATTR_NAME="address" IS_USER_CREATED="false" FEAT_INDEX="0" />
#!     <XFORM_PARM PARM_NAME="ATTRIBUTE_GRP" PARM_VALUE=""/>
#!     <XFORM_PARM PARM_NAME="ATTRIBUTE_HANDLING" PARM_VALUE=""/>
#!     <XFORM_PARM PARM_NAME="ATTR_TABLE" PARM_VALUE="&quot;&quot; address SET_TO $(SAMPLE_ADDRESS)"/>
#!     <XFORM_PARM PARM_NAME="MULTI_FEATURE_MODE" PARM_VALUE="NO"/>
#!     <XFORM_PARM PARM_NAME="NULL_ATTR_MODE_DISPLAY" PARM_VALUE="No Substitution"/>
#!     <XFORM_PARM PARM_NAME="NULL_ATTR_VALUE" PARM_VALUE="&lt;Unused&gt;"/>
#!     <XFORM_PARM PARM_NAME="NUM_PRIOR_FEATURES" PARM_VALUE="&lt;Unused&gt;"/>
#!     <XFORM_PARM PARM_NAME="NUM_SUBSEQUENT_FEATURES" PARM_VALUE="&lt;Unused&gt;"/>
#!     <XFORM_PARM PARM_NAME="TRANSFORMER_GROUP" PARM_VALUE=""/>
#!     <XFORM_PARM PARM_NAME="XFORMER_NAME" PARM_VALUE="AttributeCreator"/>
#! </TRANSFORMER>
#! <TRANSFORMER
#!   IDENTIFIER="4"
#!   TYPE="{transformer_type}"
#!   VERSION="{transformer_version}"
#!   POSITION="1420 -240"
#!   BOUNDING_RECT="1420 -240 600 95"
#!   ORDER="500000000000004"
#!   PARMS_EDITED="true"
#!   ENABLED="true"
#!   LAST_PARM_EDIT="{FME_BUILD_NUM}"
#! >
#!     <OUTPUT_FEAT NAME="Output"/>
#!     <FEAT_COLLAPSED COLLAPSED="0"/>
{mw_out_attr_xml}
#!     <OUTPUT_FEAT NAME="&lt;Rejected&gt;"/>
#!     <FEAT_COLLAPSED COLLAPSED="1"/>
{mw_rej_attr_xml}
#!     <XFORM_PARM PARM_NAME="ADDRESS_ATTRIBUTE" PARM_VALUE="address"/>
#!     <XFORM_PARM PARM_NAME="API_KEY" PARM_VALUE="$(MAILWOMAN_API_KEY)"/>
#!     <XFORM_PARM PARM_NAME="BASE_URL" PARM_VALUE="$(MAILWOMAN_BASE_URL)"/>
#!     <XFORM_PARM PARM_NAME="COUNTRY_ATTRIBUTE" PARM_VALUE=""/>
#!     <XFORM_PARM PARM_NAME="INCLUDE_STANDARDIZED" PARM_VALUE="Yes"/>
#!     <XFORM_PARM PARM_NAME="LAT_ATTRIBUTE" PARM_VALUE="lat"/>
#!     <XFORM_PARM PARM_NAME="LON_ATTRIBUTE" PARM_VALUE="lon"/>
#!     <XFORM_PARM PARM_NAME="OPERATION" PARM_VALUE="$(MAILWOMAN_OPERATION)"/>
#!     <XFORM_PARM PARM_NAME="PARAMETERS_GROUP" PARM_VALUE=""/>
#!     <XFORM_PARM PARM_NAME="POSTAL_STANDARD" PARM_VALUE="$(MAILWOMAN_POSTAL_STANDARD)"/>
#!     <XFORM_PARM PARM_NAME="REJECT_UNMATCHED" PARM_VALUE="No"/>
#!     <XFORM_PARM PARM_NAME="SET_GEOMETRY" PARM_VALUE="Yes"/>
#!     <XFORM_PARM PARM_NAME="TIMEOUT_SECONDS" PARM_VALUE="15.0"/>
#!     <XFORM_PARM PARM_NAME="TRANSFORMER_GROUP" PARM_VALUE=""/>
#!     <XFORM_PARM PARM_NAME="XFORMER_NAME" PARM_VALUE="MailwomanGeocoder"/>
#! </TRANSFORMER>
#! <TRANSFORMER
#!   IDENTIFIER="5"
#!   TYPE="Logger"
#!   VERSION="4"
#!   POSITION="2480 -180"
#!   BOUNDING_RECT="2480 -180 540 65"
#!   ORDER="500000000000005"
#!   PARMS_EDITED="true"
#!   ENABLED="true"
#!   LAST_PARM_EDIT="{FME_BUILD_NUM}"
#! >
#!     <OUTPUT_FEAT NAME="LOGGED"/>
#!     <FEAT_COLLAPSED COLLAPSED="0"/>
{log_ok_attr_xml}
#!     <XFORM_PARM PARM_NAME="FEATURE_TYPE" PARM_VALUE=""/>
#!     <XFORM_PARM PARM_NAME="LOG_FEATURE" PARM_VALUE="LOG_ONLY"/>
#!     <XFORM_PARM PARM_NAME="MAXCOORDS" PARM_VALUE="20"/>
#!     <XFORM_PARM PARM_NAME="MAXFEATS" PARM_VALUE="20"/>
#!     <XFORM_PARM PARM_NAME="MESSAGE" PARM_VALUE="Geocoded&lt;space&gt;feature:"/>
#!     <XFORM_PARM PARM_NAME="MSG_GRP" PARM_VALUE=""/>
#!     <XFORM_PARM PARM_NAME="PARAMETERS_GROUP" PARM_VALUE=""/>
#!     <XFORM_PARM PARM_NAME="SEVERITY" PARM_VALUE="INFO"/>
#!     <XFORM_PARM PARM_NAME="TRANSFORMER_GROUP" PARM_VALUE=""/>
#!     <XFORM_PARM PARM_NAME="XFORMER_NAME" PARM_VALUE="LogGeocoded"/>
#! </TRANSFORMER>
#! <TRANSFORMER
#!   IDENTIFIER="6"
#!   TYPE="Logger"
#!   VERSION="4"
#!   POSITION="2480 -420"
#!   BOUNDING_RECT="2480 -420 540 65"
#!   ORDER="500000000000006"
#!   PARMS_EDITED="true"
#!   ENABLED="true"
#!   LAST_PARM_EDIT="{FME_BUILD_NUM}"
#! >
#!     <OUTPUT_FEAT NAME="LOGGED"/>
#!     <FEAT_COLLAPSED COLLAPSED="0"/>
{log_rej_attr_xml}
#!     <XFORM_PARM PARM_NAME="FEATURE_TYPE" PARM_VALUE=""/>
#!     <XFORM_PARM PARM_NAME="LOG_FEATURE" PARM_VALUE="LOG_ONLY"/>
#!     <XFORM_PARM PARM_NAME="MAXCOORDS" PARM_VALUE="20"/>
#!     <XFORM_PARM PARM_NAME="MAXFEATS" PARM_VALUE="20"/>
#!     <XFORM_PARM PARM_NAME="MESSAGE" PARM_VALUE="Rejected&lt;space&gt;feature:"/>
#!     <XFORM_PARM PARM_NAME="MSG_GRP" PARM_VALUE=""/>
#!     <XFORM_PARM PARM_NAME="PARAMETERS_GROUP" PARM_VALUE=""/>
#!     <XFORM_PARM PARM_NAME="SEVERITY" PARM_VALUE="WARN"/>
#!     <XFORM_PARM PARM_NAME="TRANSFORMER_GROUP" PARM_VALUE=""/>
#!     <XFORM_PARM PARM_NAME="XFORMER_NAME" PARM_VALUE="LogRejected"/>
#! </TRANSFORMER>
#! </TRANSFORMERS>
#! <FEAT_LINKS>
#! <FEAT_LINK
#!   IDENTIFIER="7"
#!   SOURCE_NODE="2"
#!   TARGET_NODE="3"
#!   SOURCE_PORT_DESC="fo 0 CREATED"
#!   TARGET_PORT_DESC="fi 0 "
#!   ENABLED="true"
#!   EXECUTION_IDX="0"
#!   HIDDEN="false"
#!   COLOUR="0.050980392156862744,0.050980392156862744,0.047058823529411764,1"
#!   PEN_WIDTH="4"
#!   PEN_STYLE="1"
#!   LINK_STYLE_NAME="&lt;Default&gt;"
#!   EXTRA_POINTS=""
#! />
#! <FEAT_LINK
#!   IDENTIFIER="8"
#!   SOURCE_NODE="3"
#!   TARGET_NODE="4"
#!   SOURCE_PORT_DESC="fo 0 OUTPUT"
#!   TARGET_PORT_DESC="fi 0 "
#!   ENABLED="true"
#!   EXECUTION_IDX="0"
#!   HIDDEN="false"
#!   COLOUR="0.050980392156862744,0.050980392156862744,0.047058823529411764,1"
#!   PEN_WIDTH="4"
#!   PEN_STYLE="1"
#!   LINK_STYLE_NAME="&lt;Default&gt;"
#!   EXTRA_POINTS=""
#! />
#! <FEAT_LINK
#!   IDENTIFIER="9"
#!   SOURCE_NODE="4"
#!   TARGET_NODE="5"
#!   SOURCE_PORT_DESC="fo 0 Output"
#!   TARGET_PORT_DESC="fi 0 "
#!   ENABLED="true"
#!   EXECUTION_IDX="0"
#!   HIDDEN="false"
#!   COLOUR="0.062745098039215685,0.72549019607843135,0.50588235294117645,1"
#!   PEN_WIDTH="4"
#!   PEN_STYLE="1"
#!   LINK_STYLE_NAME="&lt;Default&gt;"
#!   EXTRA_POINTS=""
#! />
#! <FEAT_LINK
#!   IDENTIFIER="10"
#!   SOURCE_NODE="4"
#!   TARGET_NODE="6"
#!   SOURCE_PORT_DESC="fo 1 &lt;Rejected&gt;"
#!   TARGET_PORT_DESC="fi 0 "
#!   ENABLED="true"
#!   EXECUTION_IDX="0"
#!   HIDDEN="false"
#!   COLOUR="0.85098039215686272,0.46666666666666667,0.023529411764705882,1"
#!   PEN_WIDTH="4"
#!   PEN_STYLE="1"
#!   LINK_STYLE_NAME="&lt;Default&gt;"
#!   EXTRA_POINTS=""
#! />
#! </FEAT_LINKS>
#! <BREAKPOINTS>
#! </BREAKPOINTS>
#! <ATTR_LINKS>
#! </ATTR_LINKS>
#! <SUBDOCUMENTS>
#! </SUBDOCUMENTS>
#! <LOOKUP_TABLES>
#! </LOOKUP_TABLES>
#! </WORKSPACE>

FME_PYTHON_VERSION 312
ARCGIS_COMPATIBILITY ARCGIS_AUTO
# ============================================================================
DEFAULT_MACRO MAILWOMAN_BASE_URL http://localhost:9895

DEFAULT_MACRO MAILWOMAN_OPERATION geocode

DEFAULT_MACRO SAMPLE_ADDRESS 1600 Pennsylvania Ave NW, Washington, DC 20500

DEFAULT_MACRO MAILWOMAN_POSTAL_STANDARD national

DEFAULT_MACRO MAILWOMAN_API_KEY

# ============================================================================
INCLUDE [ if {{{{$(MAILWOMAN_BASE_URL$encode)}} == {{}}}} {{ puts_real {{Parameter 'MAILWOMAN_BASE_URL' must be given a value.}}; exit 1; }}; ]
INCLUDE [ if {{{{$(MAILWOMAN_OPERATION$encode)}} == {{}}}} {{ puts_real {{Parameter 'MAILWOMAN_OPERATION' must be given a value.}}; exit 1; }}; ]
INCLUDE [ if {{{{$(SAMPLE_ADDRESS$encode)}} == {{}}}} {{ puts_real {{Parameter 'SAMPLE_ADDRESS' must be given a value.}}; exit 1; }}; ]
#! START_HEADER
#! START_WB_HEADER
READER_TYPE MULTI_READER
WRITER_TYPE MULTI_WRITER
WRITER_KEYWORD MULTI_DEST
MULTI_DEST_DATASET null
#! END_WB_HEADER
#! START_WB_HEADER
#! END_WB_HEADER
#! END_HEADER

LOG_TIMINGS YES
LOG_MAX_FEATURES 200
LOG_MAX_RECORDED_FEATURES 200
FME_REPROJECTION_ENGINE FME
FME_IMPLICIT_CSMAP_REPROJECTION_MODE Auto
FME_GEOMETRY_HANDLING Enhanced
FME_STROKE_MAX_DEVIATION 0
FME_NAMES_ENCODING UTF-8
FME_BULK_MODE_THRESHOLD 2000
LAST_SAVE_BUILD "{LAST_SAVE_BUILD}"
MAPPING_FILE_ID Mailwoman<space>-<space>Offline<space>Address<space>Geocoding
# -------------------------------------------------------------------------

MULTI_READER_CONTINUE_ON_READER_FAILURE No

# -------------------------------------------------------------------------

MACRO FME_VIEWER_APP fmedatainspector
DEFAULT_MACRO WORKSPACE_NAME Mailwoman_Offline_Address_Geocoding
# -------------------------------------------------------------------------

INCLUDE [ if {{[info exists env(FME_TEMP)] && [file isdirectory $env(FME_TEMP)]}} {{set gVisualizerTemp $env(FME_TEMP)}}  elseif {{[info exists env(TEMP)] && [file isdirectory $env(TEMP)]}}  {{set gVisualizerTemp $env(TEMP)}}  elseif {{ $tcl_platform(platform) == "unix" }} {{set gVisualizerTemp "/tmp"}} else {{set gVisualizerTemp c:}};  regsub -all {{[ ,&]}} {{$(WORKSPACE_NAME)}} {{_}} wsname; set gVisualizerTemp $gVisualizerTemp/${{wsname}}_[clock format [clock seconds] -format %H%M%S];  puts "MACRO WORKSPACE_TEMP_DIR $gVisualizerTemp"; ]
MACRO VISUALIZER_FEATURE_FILE $(WORKSPACE_TEMP_DIR)/inspector.ffs
MACRO VISUALIZER_CREATE_SPATIAL_INDEX YES
DEFAULT_MACRO WB_CURRENT_CONTEXT
# -------------------------------------------------------------------------
Tcl2 proc Creator_CoordSysRemover {{}} {{   global FME_CoordSys;   set FME_CoordSys {{}}; }}
MACRO Creator_XML     NOT_ACTIVATED
MACRO Creator_CLASSIC NOT_ACTIVATED
MACRO Creator_2D3D    2D_GEOMETRY
MACRO Creator_COORDS  <Unused>
INCLUDE [ if {{ {{Geometry Object}} == {{Geometry Object}} }} {{            puts {{MACRO Creator_XML *}} }} ]
FACTORY_DEF {{$(Creator_XML)}} CreationFactory    FACTORY_NAME {{ Creator_XML_Creator }}    CREATE_AT_END {{ no }}    OUTPUT {{ FEATURE_TYPE _____CREATED______        @Geometry(FROM_ENCODED_STRING,<lt>?xml<space>version=<quote>1.0<quote><space>encoding=<quote>US_ASCII<quote><space>standalone=<quote>no<quote><space>?<gt><lt>geometry<space>dimension=<quote>2<quote><gt><lt>null<solidus><gt><lt><solidus>geometry<gt>) }}
FACTORY_DEF {{$(Creator_CLASSIC)}} CreationFactory    FACTORY_NAME {{ Creator_CLASSIC_Creator }}    $(Creator_2D3D) {{ $(Creator_COORDS) }}    CREATE_AT_END {{ no }}    OUTPUT {{ FEATURE_TYPE _____CREATED______ }}
FACTORY_DEF {{*}} TeeFactory    FACTORY_NAME {{ Creator_Cloner }}    INPUT FEATURE_TYPE _____CREATED______        @Tcl2(Creator_CoordSysRemover)        @CoordSys()    NUMBER_OF_COPIES {{ 1 }}    COPY_NUMBER_ATTRIBUTE {{ "_creation_instance" }}    OUTPUT {{ FEATURE_TYPE Creator_CREATED        fme_feature_type Creator         }}
FACTORY_DEF * BranchingFactory   FACTORY_NAME "Creator_CREATED Brancher -1 7"   INPUT FEATURE_TYPE Creator_CREATED   TARGET_FACTORY "$(WB_CURRENT_CONTEXT)_CREATOR_BRANCH_TARGET"   MAXIMUM_COUNT None   OUTPUT PASSED FEATURE_TYPE *
# -------------------------------------------------------------------------
FACTORY_DEF * TeeFactory   FACTORY_NAME "$(WB_CURRENT_CONTEXT)_CREATOR_BRANCH_TARGET"   INPUT FEATURE_TYPE *  OUTPUT FEATURE_TYPE *
# -------------------------------------------------------------------------
FACTORY_DEF {{*}} AttrSetFactory    FACTORY_NAME {{ AttributeCreator }}    COMMAND_PARM_EVALUATION SINGLE_PASS    INPUT  FEATURE_TYPE Creator_CREATED    MULTI_FEATURE_MODE {{ NO }}    NULL_ATTR_MODE {{ NO_OP }}    ATTRSET_CREATE_DIRECTIVES _PROPAGATE_MISSING_FDIV    ATTR_ACTION {{ "" "address" "SET_TO" "$(SAMPLE_ADDRESS$encode)" }}    OUTPUT {{ OUTPUT FEATURE_TYPE AttributeCreator_OUTPUT        }}
# -------------------------------------------------------------------------
FACTORY_DEF * TeeFactory
   FACTORY_NAME MailwomanGeocoder_PARAM_INJECTOR
   INPUT FEATURE_TYPE AttributeCreator_OUTPUT
   OUTPUT FEATURE_TYPE MailwomanGeocoder_READY
      @SupplyAttributes(___MAILWOMAN_BASE_URL___, "$(MAILWOMAN_BASE_URL)")
      @SupplyAttributes(___MAILWOMAN_API_KEY___, "$(MAILWOMAN_API_KEY)")
      @SupplyAttributes(___MAILWOMAN_OPERATION___, "$(MAILWOMAN_OPERATION)")
      @SupplyAttributes(___MAILWOMAN_ADDRESS_ATTR___, address)
      @SupplyAttributes(___MAILWOMAN_LAT_ATTR___, lat)
      @SupplyAttributes(___MAILWOMAN_LON_ATTR___, lon)
      @SupplyAttributes(___MAILWOMAN_COUNTRY_ATTR___, "")
      @SupplyAttributes(___MAILWOMAN_INCLUDE_STANDARDIZED___, Yes)
      @SupplyAttributes(___MAILWOMAN_POSTAL_STANDARD___, "$(MAILWOMAN_POSTAL_STANDARD)")
      @SupplyAttributes(___MAILWOMAN_SET_GEOMETRY___, Yes)
      @SupplyAttributes(___MAILWOMAN_REJECT_UNMATCHED___, No)
      @SupplyAttributes(___MAILWOMAN_TIMEOUT___, 15.0)

FACTORY_DEF * PythonFactory
   FACTORY_NAME MailwomanGeocoder
   INPUT FEATURE_TYPE MailwomanGeocoder_READY
   SYMBOL_NAME mailwoman_fme.transformer.MailwomanTransformer
   OUTPUT PYOUTPUT FEATURE_TYPE MailwomanGeocoder_PROCESSED

FACTORY_DEF * TestFactory
   FACTORY_NAME MailwomanGeocoder_REJECT_ROUTER
   INPUT FEATURE_TYPE MailwomanGeocoder_PROCESSED
   TEST @Value(fme_rejection_code) != ""
   BOOLEAN_OPERATOR OR
   OUTPUT PASSED FEATURE_TYPE MailwomanGeocoder_<Rejected>
   OUTPUT FAILED FEATURE_TYPE MailwomanGeocoder_Output
# -------------------------------------------------------------------------
INCLUDE [ FME_CleanseFMEUUID {{{LOG_OUT_UUID}}} ]
MACRO LOGGABLE_XFORMER_NAME LogGeocoded
FACTORY_DEF {{*}} TeeFactory    FACTORY_NAME {{ LogGeocoded_Logger }}    INPUT  FEATURE_TYPE MailwomanGeocoder_Output    OUTPUT {{ FEATURE_TYPE LogGeocoded_LOGGED                  @Log(ENCODED, "$(LOGGABLE_XFORMER_NAME$encode):<space>Geocoded<space>feature:","20","20","",INFO,LOG_ONLY,$(FME_UUID_SAFE))                   }}
FACTORY_DEF * TeeFactory   FACTORY_NAME "LogGeocoded LOGGED Transformer Output Nuker"   INPUT FEATURE_TYPE LogGeocoded_LOGGED
# -------------------------------------------------------------------------
INCLUDE [ FME_CleanseFMEUUID {{{LOG_REJ_UUID}}} ]
MACRO LOGGABLE_XFORMER_NAME LogRejected
FACTORY_DEF {{*}} TeeFactory    FACTORY_NAME {{ LogRejected_Logger }}    INPUT  FEATURE_TYPE MailwomanGeocoder_<Rejected>    OUTPUT {{ FEATURE_TYPE LogRejected_LOGGED                  @Log(ENCODED, "$(LOGGABLE_XFORMER_NAME$encode):<space>Rejected<space>feature:","20","20","",WARN,LOG_ONLY,$(FME_UUID_SAFE))                   }}
FACTORY_DEF * TeeFactory   FACTORY_NAME "LogRejected LOGGED Transformer Output Nuker"   INPUT FEATURE_TYPE LogRejected_LOGGED
# -------------------------------------------------------------------------

FACTORY_DEF * RoutingFactory FACTORY_NAME "Destination Feature Type Routing Correlator"   COMMAND_PARM_EVALUATION SINGLE_PASS   INPUT FEATURE_TYPE *   FEATURE_TYPE_ATTRIBUTE __wb_out_feat_type__   OUTPUT ROUTED FEATURE_TYPE *    OUTPUT NOT_ROUTED FEATURE_TYPE __nuke_me__ @Tcl2("FME_StatMessage 818059 [FME_GetAttribute fme_template_feature_type] 818060 818061 fme_warn")
# -------------------------------------------------------------------------

FACTORY_DEF * TeeFactory   FACTORY_NAME "Final Output Nuker"   INPUT FEATURE_TYPE __nuke_me__
"""


def build_template_info_xml(*, save_date: str = DEFAULT_SAVE_DATE) -> str:
    """Build FME Hub templateInfo.xml plist metadata."""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.1">
   <dict>
      <elem>
         <key>Category</key>
         <string>{CATEGORY}</string>
      </elem>
      <elem>
         <key>Description</key>
         <string>{_xml_text(DESCRIPTION_HTML)}</string>
      </elem>
      <elem>
         <key>FmeBuildNum</key>
         <string>{FME_BUILD_NUM}</string>
      </elem>
      <elem>
         <key>History</key>
         <string>{_xml_text(HISTORY_ENTRY)}</string>
      </elem>
      <elem>
         <key>Items</key>
         <array>
            <dict>
               <elem>
                  <key>Name</key>
                  <string>{_xml_text(FMW_FILENAME)}</string>
               </elem>
               <elem>
                  <key>Role</key>
                  <string>Primary</string>
               </elem>
               <elem>
                  <key>Title</key>
                  <string>{_xml_text(TITLE)}</string>
               </elem>
            </dict>
         </array>
      </elem>
      <elem>
         <key>LastSaveBuild</key>
         <string>{_xml_text(LAST_SAVE_BUILD)}</string>
      </elem>
      <elem>
         <key>LastSaveDate</key>
         <string>{save_date}</string>
      </elem>
      <elem>
         <key>Name</key>
         <string>{_xml_text(FMWT_FILENAME)}</string>
      </elem>
      <elem>
         <key>OriginalFiles</key>
         <array/>
      </elem>
      <elem>
         <key>PrimaryDocument</key>
         <string>{_xml_text(FMW_FILENAME)}</string>
      </elem>
      <elem>
         <key>Title</key>
         <string>{_xml_text(TITLE)}</string>
      </elem>
      <elem>
         <key>Usage</key>
         <string>{_xml_text(USAGE_HTML)}</string>
      </elem>
      <elem>
         <key>UseMarkdown</key>
         <string>YES</string>
      </elem>
   </dict>
</plist>
"""


def validate_fmwt(fmwt_path: Path, *, repo_root: Path = REPO_ROOT) -> None:
    """Validate ZIP structure, XML headers, FME Hub category, parameter parity, and preview PNG."""
    package_name, package_version, transformer_type, _ = _load_package_identity(repo_root)
    fmx_path = repo_root / "transformers" / "MailwomanGeocoder.fmx"

    with zipfile.ZipFile(fmwt_path, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise ValueError(f"Corrupt zip entry: {bad}")
        names = set(zf.namelist())
        expected = {FMW_FILENAME, "templateInfo.xml", "canvas_preview.png"}
        if names != expected:
            raise ValueError(f"Unexpected archive entries: {sorted(names)} != {sorted(expected)}")

        ti_root = ET.fromstring(zf.read("templateInfo.xml"))
        if ti_root.tag != "plist":
            raise ValueError(f"templateInfo.xml root tag must be 'plist', got {ti_root.tag!r}")
        ti_dict = ti_root.find("dict")
        if ti_dict is None:
            raise ValueError("templateInfo.xml missing <dict>")
        ti_entries: dict[str, str] = {}
        for elem in ti_dict.findall("elem"):
            key_el = elem.find("key")
            str_el = elem.find("string")
            if key_el is not None and key_el.text and str_el is not None:
                ti_entries[key_el.text] = str_el.text or ""
        if ti_entries.get("Category") not in ALLOWED_FME_HUB_CATEGORIES:
            raise ValueError(f"Disallowed FME Hub category: {ti_entries.get('Category')!r}")

        fmw_text = zf.read(FMW_FILENAME).decode("utf-8")
        xml_lines: list[str] = []
        for line in fmw_text.splitlines():
            if line.startswith("#! "):
                xml_lines.append(line[3:])
                if line.strip() == "#! </WORKSPACE>":
                    break
        ws_root = ET.fromstring("\n".join(xml_lines))
        if ws_root.tag != "WORKSPACE":
            raise ValueError(f".fmw root tag must be 'WORKSPACE', got {ws_root.tag!r}")
        if ws_root.attrib.get("CATEGORY") != ti_entries.get("Category"):
            raise ValueError("WORKSPACE CATEGORY does not match templateInfo.xml Category")

        up = ws_root.find("USER_PARAMETERS")
        if up is None or "FORM" not in up.attrib:
            raise ValueError("Missing USER_PARAMETERS FORM attribute")
        form_data = json.loads(base64.b64decode(up.attrib["FORM"]).decode("utf-8"))
        if len(form_data.get("parameters", [])) != 5:
            raise ValueError("Expected 5 published parameters in USER_PARAMETERS FORM")

        pkg = ws_root.find("FMESERVER/DEPENDENCIES/PACKAGES/PACKAGE")
        if pkg is None or pkg.attrib.get("NAME") != package_name or pkg.attrib.get("VERSION") != package_version:
            raise ValueError("PACKAGE dependency does not match package.yml")

        xforms = {x.attrib["IDENTIFIER"]: x for x in ws_root.findall("TRANSFORMERS/TRANSFORMER")}
        comments = {c.attrib["IDENTIFIER"]: c for c in ws_root.findall("COMMENTS/COMMENT")}
        all_ids = set(xforms) | set(comments)

        for link in ws_root.findall("FEAT_LINKS/FEAT_LINK"):
            if link.attrib["SOURCE_NODE"] not in xforms or link.attrib["TARGET_NODE"] not in xforms:
                raise ValueError(f"FEAT_LINK {link.attrib['IDENTIFIER']} references unknown transformer")

        for bm in ws_root.findall("BOOKMARKS/BOOKMARK"):
            for cid in bm.attrib["CONTENTS"].split():
                if cid not in all_ids:
                    raise ValueError(f"BOOKMARK {bm.attrib['IDENTIFIER']} references unknown node {cid}")

        fmx_text = fmx_path.read_text(encoding="utf-8")
        fmx_params = set(re.findall(r"^PARAMETER_NAME:\s*(\S+)", fmx_text, re.M)) | {"XFORMER_NAME"}
        mw_nodes = [x for x in xforms.values() if x.attrib["TYPE"] == transformer_type]
        if len(mw_nodes) != 1:
            raise ValueError(f"Expected 1 {transformer_type} transformer, found {len(mw_nodes)}")
        mw_params = {p.attrib["PARM_NAME"] for p in mw_nodes[0].findall("XFORM_PARM")}
        if mw_params != fmx_params:
            raise ValueError(f"MailwomanGeocoder parameter mismatch: {sorted(mw_params ^ fmx_params)}")

        png_bytes = zf.read("canvas_preview.png")
        _validate_png_bytes(png_bytes, "canvas_preview.png")
        a0 = ws_root.attrib.get("A0_PREVIEW_IMAGE", "")
        if not a0.startswith("data:image/png;base64,"):
            raise ValueError("A0_PREVIEW_IMAGE must be a PNG data URI")
        if base64.b64decode(a0.split(",", 1)[1]) != png_bytes:
            raise ValueError("A0_PREVIEW_IMAGE does not match canvas_preview.png")

        mapping = fmw_text.split("#! </WORKSPACE>", 1)[1]
        if "{{{{" in mapping or "INCLUDE [ if {{$(MAILWOMAN_BASE_URL$encode)} == {}}" not in mapping:
            raise ValueError("Mapping section Tcl macro escaping check failed")


def _write_zip_bytes(zf: zipfile.ZipFile, arcname: str, data: bytes) -> None:
    info = zipfile.ZipInfo(filename=arcname, date_time=DETERMINISTIC_ZIP_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    zf.writestr(info, data)


def build_fmwt(
    *,
    repo_root: Path = REPO_ROOT,
    output_dir: Path | None = None,
    copy_to: Path | None = None,
    save_date: str = DEFAULT_SAVE_DATE,
) -> Path:
    """Build and validate the Mailwoman starter workspace template (.fmwt)."""
    package_name, package_version, transformer_type, transformer_version = _load_package_identity(repo_root)
    preview_path = repo_root / "templates" / "canvas_preview.png"
    if not preview_path.is_file():
        raise FileNotFoundError(f"Template preview image not found at {preview_path}")
    preview_png = preview_path.read_bytes()
    _validate_png_bytes(preview_png, str(preview_path))

    fmw_text = build_fmw(
        preview_png,
        package_name=package_name,
        package_version=package_version,
        transformer_type=transformer_type,
        transformer_version=transformer_version,
        save_date=save_date,
    )
    template_info = build_template_info_xml(save_date=save_date)

    dest_dir = output_dir or (repo_root / "dist")
    dest_dir.mkdir(parents=True, exist_ok=True)
    fmwt_path = dest_dir / FMWT_FILENAME

    with zipfile.ZipFile(fmwt_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        _write_zip_bytes(zf, FMW_FILENAME, fmw_text.encode("utf-8"))
        _write_zip_bytes(zf, "templateInfo.xml", template_info.encode("utf-8"))
        _write_zip_bytes(zf, "canvas_preview.png", preview_png)

    validate_fmwt(fmwt_path, repo_root=repo_root)

    if copy_to is not None:
        copy_to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(fmwt_path, copy_to)

    return fmwt_path


def sha256_file(path: Path) -> str:
    """Return the lowercase hexadecimal SHA-256 digest for ``path``."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build and validate the Mailwoman FME Hub starter template (.fmwt).")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=REPO_ROOT / "dist",
        help="Directory where the .fmwt archive will be written (default: dist/).",
    )
    parser.add_argument(
        "--copy-to",
        type=Path,
        default=None,
        help="Optional destination file path to copy the built .fmwt archive to.",
    )
    args = parser.parse_args(argv)

    fmwt_path = build_fmwt(output_dir=args.output_dir, copy_to=args.copy_to)
    digest = sha256_file(fmwt_path)
    print(f"Built {fmwt_path} ({fmwt_path.stat().st_size} bytes, sha256={digest})")
    if args.copy_to is not None:
        print(f"Copied verified template to {args.copy_to}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
