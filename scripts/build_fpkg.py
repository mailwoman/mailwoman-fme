#!/usr/bin/env python3
"""Validate package.yml and build a Safe Software FME Package (.fpkg) archive."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import shutil
import struct
import sys
import zipfile
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
DETERMINISTIC_ZIP_TIME = (2026, 1, 1, 0, 0, 0)

REQUIRED_MANIFEST_KEYS = (
    "fpkg_version",
    "uid",
    "publisher_uid",
    "name",
    "description",
    "version",
    "minimum_fme_build",
    "author",
    "package_content",
)
OPTIONAL_MANIFEST_KEYS = ("unsupported_from_build",)
ALLOWED_MANIFEST_KEYS = frozenset(REQUIRED_MANIFEST_KEYS + OPTIONAL_MANIFEST_KEYS)
ALLOWED_AUTHOR_KEYS = frozenset(("name", "email"))
ALLOWED_PACKAGE_CONTENT_KEYS = frozenset(
    (
        "formats",
        "transformers",
        "web_services",
        "web_filesystems",
        "python_packages",
        "application_plugins",
    )
)
REQUIRED_ROOT_FILES = ("package.yml", "README.md", "CHANGES.md")

UID_PATTERN = re.compile(r"^[a-z0-9](?!.*--)[a-z0-9-]{1,30}[a-z0-9]$")
SEMVER_PATTERN = re.compile(r"^[0-9]{1,9}\.[0-9]{1,9}\.[0-9]{1,9}$")
MIN_FME_BUILD = 19000
MIN_UNSUPPORTED_FME_BUILD = 26000
MIN_ICON_DIMENSION = 200
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _is_int(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, int)


def _validate_icon_png(icon_path: Path) -> None:
    data = icon_path.read_bytes()
    if len(data) < 24 or not data.startswith(PNG_SIGNATURE) or data[12:16] != b"IHDR":
        raise ValueError(f"{icon_path} is not a valid PNG file")
    width, height = struct.unpack(">II", data[16:24])
    if width < MIN_ICON_DIMENSION or height < MIN_ICON_DIMENSION:
        raise ValueError(
            f"{icon_path} must be at least {MIN_ICON_DIMENSION}x{MIN_ICON_DIMENSION}, "
            f"got {width}x{height}"
        )
    if width != height:
        raise ValueError(f"{icon_path} must be square, got {width}x{height}")


def _validate_fmx_definition(
    fmx_path: Path,
    expected_fqname: str,
    expected_version: int,
) -> None:
    lines = fmx_path.read_text(encoding="utf-8").splitlines()
    start_indices = [
        idx for idx, line in enumerate(lines) if line.startswith("TRANSFORMER_NAME")
    ]
    if not start_indices:
        raise ValueError(f"{fmx_path} defines no TRANSFORMER_NAME blocks")

    versions_found: list[tuple[str, int]] = []
    for pos, start_idx in enumerate(start_indices):
        end_idx = start_indices[pos + 1] if pos + 1 < len(start_indices) else len(lines)
        props: dict[str, str] = {}
        for line in lines[start_idx:end_idx]:
            match = re.match(r"^(.+?):\s+(.+?)$", line)
            if match:
                key = match.group(1).strip()
                if not key.startswith("PARAMETER_"):
                    props[key] = match.group(2).strip()
        tx_name = props.get("TRANSFORMER_NAME")
        tx_ver_raw = props.get("VERSION")
        if not tx_name or tx_ver_raw is None:
            raise ValueError(f"{fmx_path} block is missing TRANSFORMER_NAME or VERSION")
        try:
            tx_ver = int(tx_ver_raw)
        except ValueError as exc:
            raise ValueError(f"{fmx_path} has non-integer VERSION {tx_ver_raw!r}") from exc
        if tx_ver < 1:
            raise ValueError(f"{fmx_path} has invalid transformer version {tx_ver}")
        if tx_name != expected_fqname:
            raise ValueError(
                f"{fmx_path} TRANSFORMER_NAME must be {expected_fqname!r}, got {tx_name!r}"
            )
        versions_found.append((tx_name, tx_ver))

    latest_version = versions_found[0][1]
    if latest_version != expected_version:
        raise ValueError(
            f"{fmx_path} latest VERSION is {latest_version}, "
            f"expected {expected_version} from package.yml"
        )


def _validate_fmxj_definition(
    fmxj_path: Path,
    expected_fqname: str,
    expected_version: int,
) -> None:
    data = json.loads(fmxj_path.read_text(encoding="utf-8"))
    info = data.get("info")
    versions = data.get("versions")
    if not isinstance(info, dict) or not isinstance(versions, list) or not versions:
        raise ValueError(f"{fmxj_path} must define 'info' and a non-empty 'versions' list")
    tx_name = info.get("name")
    if tx_name != expected_fqname:
        raise ValueError(
            f"{fmxj_path} info.name must be {expected_fqname!r}, got {tx_name!r}"
        )
    latest_version = versions[0].get("version")
    if latest_version != expected_version:
        raise ValueError(
            f"{fmxj_path} latest version is {latest_version!r}, "
            f"expected {expected_version} from package.yml"
        )


def validate_package_manifest(
    manifest: dict[str, Any],
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    """Validate ``package.yml`` and required package files against FME Package Spec v1."""
    if not isinstance(manifest, dict):
        raise ValueError("package.yml must parse to a YAML mapping")

    missing = [key for key in REQUIRED_MANIFEST_KEYS if key not in manifest]
    if missing:
        raise ValueError(f"package.yml is missing required keys: {', '.join(missing)}")

    unexpected = sorted(set(manifest.keys()) - ALLOWED_MANIFEST_KEYS)
    if unexpected:
        raise ValueError(
            f"package.yml contains unexpected keys disallowed by fpkg-spec: {', '.join(unexpected)}"
        )

    if not _is_int(manifest["fpkg_version"]) or manifest["fpkg_version"] != 1:
        raise ValueError(f"fpkg_version must be 1, got {manifest['fpkg_version']!r}")

    for str_key in ("uid", "publisher_uid", "name", "description", "version"):
        val = manifest[str_key]
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"package.yml field {str_key!r} must be a non-empty string")

    for id_key in ("uid", "publisher_uid"):
        if not UID_PATTERN.match(manifest[id_key]):
            raise ValueError(
                f"package.yml field {id_key!r} ({manifest[id_key]!r}) must match "
                f"{UID_PATTERN.pattern}"
            )

    if not SEMVER_PATTERN.match(manifest["version"]):
        raise ValueError(
            f"package.yml field 'version' ({manifest['version']!r}) must follow "
            "Semantic Versioning (MAJOR.MINOR.PATCH)"
        )

    min_build = manifest["minimum_fme_build"]
    if not _is_int(min_build) or min_build < MIN_FME_BUILD:
        raise ValueError(f"minimum_fme_build must be an integer >= {MIN_FME_BUILD}")

    if "unsupported_from_build" in manifest:
        unsup_build = manifest["unsupported_from_build"]
        if not _is_int(unsup_build) or unsup_build < MIN_UNSUPPORTED_FME_BUILD:
            raise ValueError(
                f"unsupported_from_build must be an integer >= {MIN_UNSUPPORTED_FME_BUILD}"
            )
        if unsup_build <= min_build:
            raise ValueError("unsupported_from_build must be greater than minimum_fme_build")

    author = manifest["author"]
    if not isinstance(author, dict):
        raise ValueError("package.yml field 'author' must be a mapping")
    unexpected_author = sorted(set(author.keys()) - ALLOWED_AUTHOR_KEYS)
    if unexpected_author:
        raise ValueError(
            f"package.yml author contains unexpected keys: {', '.join(unexpected_author)}"
        )
    if not isinstance(author.get("name"), str) or not author["name"].strip():
        raise ValueError("package.yml author.name must be a non-empty string")
    if "email" in author and (not isinstance(author["email"], str) or not author["email"].strip()):
        raise ValueError("package.yml author.email must be a non-empty string when provided")

    for req_file in REQUIRED_ROOT_FILES:
        req_path = repo_root / req_file
        if not req_path.is_file():
            raise FileNotFoundError(f"required fpkg-spec file {req_file!r} missing at {req_path}")
        if not req_path.read_text(encoding="utf-8").strip():
            raise ValueError(f"required fpkg-spec file {req_file!r} must not be empty")

    icon_path = repo_root / "icon.png"
    if icon_path.is_file():
        _validate_icon_png(icon_path)

    content = manifest["package_content"]
    if not isinstance(content, dict) or not content:
        raise ValueError("package_content must be a non-empty mapping")

    unexpected_content = sorted(set(content.keys()) - ALLOWED_PACKAGE_CONTENT_KEYS)
    if unexpected_content:
        raise ValueError(
            f"package_content contains unexpected keys: {', '.join(unexpected_content)}"
        )

    transformers = content.get("transformers")
    if not isinstance(transformers, list) or not transformers:
        raise ValueError("package_content.transformers must be a non-empty list")

    seen_transformers: set[str] = set()
    for entry in transformers:
        if not isinstance(entry, dict):
            raise ValueError("each transformer entry must be a mapping")
        if set(entry.keys()) != {"name", "version"}:
            raise ValueError("each transformer entry must define only 'name' and 'version'")
        tx_name = entry["name"]
        tx_version = entry["version"]
        if not isinstance(tx_name, str) or not tx_name.strip():
            raise ValueError("each transformer entry must define a non-empty string 'name'")
        if not _is_int(tx_version) or tx_version < 1:
            raise ValueError(f"transformer {tx_name!r} must define an integer 'version' >= 1")
        if tx_name.lower() in seen_transformers:
            raise ValueError(f"duplicate transformer entry {tx_name!r} in package_content")
        seen_transformers.add(tx_name.lower())

        fmx_path = repo_root / "transformers" / f"{tx_name}.fmx"
        fmxj_path = repo_root / "transformers" / f"{tx_name}.fmxj"
        if fmx_path.is_file() and fmxj_path.is_file():
            raise ValueError(f"transformer {tx_name!r} cannot define both .fmx and .fmxj")
        if not fmx_path.is_file() and not fmxj_path.is_file():
            raise FileNotFoundError(
                f"declared transformer {tx_name!r} not found under transformers/"
            )

        doc_path = repo_root / "transformers" / f"{tx_name}.md"
        if not doc_path.is_file():
            raise FileNotFoundError(
                f"required transformer documentation missing at {doc_path}"
            )
        doc_text = doc_path.read_text(encoding="utf-8").strip()
        if not doc_text:
            raise ValueError(f"transformer documentation {doc_path} must not be empty")
        if doc_text.startswith("#"):
            raise ValueError(
                f"transformer documentation {doc_path} should not start with a Markdown heading "
                "(FME Workbench 2023.1+ prepends the transformer heading automatically)"
            )

        expected_fqname = f"{manifest['publisher_uid']}.{manifest['uid']}.{tx_name}"
        if fmx_path.is_file():
            _validate_fmx_definition(fmx_path, expected_fqname, tx_version)
        else:
            _validate_fmxj_definition(fmxj_path, expected_fqname, tx_version)

    py_packages = content.get("python_packages")
    if not isinstance(py_packages, list) or not py_packages:
        raise ValueError("package_content.python_packages must be a non-empty list")

    seen_py_packages: set[str] = set()
    for pkg in py_packages:
        if not isinstance(pkg, dict) or set(pkg.keys()) != {"name"}:
            raise ValueError("each python_packages entry must define only 'name'")
        pkg_name = pkg["name"]
        if not isinstance(pkg_name, str) or not pkg_name.strip():
            raise ValueError("each python_packages entry must define a non-empty string 'name'")
        if pkg_name.lower() in seen_py_packages:
            raise ValueError(f"duplicate python_packages entry {pkg_name!r} in package_content")
        seen_py_packages.add(pkg_name.lower())
        pkg_dir = repo_root / "src" / pkg_name
        if not pkg_dir.is_dir():
            raise FileNotFoundError(
                f"declared python package {pkg_name!r} not found at {pkg_dir}"
            )

    return manifest


def load_package_manifest(repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    """Load and validate ``package.yml`` from ``repo_root``."""
    manifest_path = repo_root / "package.yml"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"package.yml not found at {manifest_path}")
    manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    return validate_package_manifest(manifest, repo_root=repo_root)


def _record_hash(data: bytes) -> str:
    digest = hashlib.sha256(data).digest()
    encoded = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return f"sha256={encoded}"


def _write_zip_bytes(zf: zipfile.ZipFile, arcname: str, data: bytes) -> None:
    info = zipfile.ZipInfo(filename=arcname, date_time=DETERMINISTIC_ZIP_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    zf.writestr(info, data)


def build_wheel(
    package_name: str,
    version: str,
    output_dir: Path,
    *,
    repo_root: Path = REPO_ROOT,
) -> Path:
    """Build a PEP 427 pure-Python wheel for ``package_name`` with zero runtime dependencies."""
    src_pkg_dir = repo_root / "src" / package_name
    if not src_pkg_dir.is_dir():
        raise FileNotFoundError(f"Python package directory not found: {src_pkg_dir}")

    output_dir.mkdir(parents=True, exist_ok=True)
    wheel_filename = f"{package_name}-{version}-py3-none-any.whl"
    wheel_path = output_dir / wheel_filename
    dist_info = f"{package_name}-{version}.dist-info"

    readme_text = (repo_root / "README.md").read_text(encoding="utf-8")
    license_bytes = (repo_root / "LICENSE").read_bytes()

    metadata_text = "\n".join(
        [
            "Metadata-Version: 2.1",
            f"Name: {package_name.replace('_', '-')}",
            f"Version: {version}",
            (
                "Summary: Safe Software FME Hub custom transformer package for offline "
                "postal-address parsing, geocoding, reverse geocoding, and standardization "
                "with Mailwoman"
            ),
            "Home-page: https://mailwoman.post",
            "Author: Teffen Ellis",
            "Author-email: teffen@mailwoman.post",
            "License: MIT",
            "Requires-Python: >=3.10",
            "Description-Content-Type: text/markdown",
            "",
            readme_text,
        ]
    )

    wheel_meta_text = "\n".join(
        [
            "Wheel-Version: 1.0",
            "Generator: mailwoman-fme-build-fpkg",
            "Root-Is-Purelib: true",
            "Tag: py3-none-any",
            "",
        ]
    )

    top_level_text = f"{package_name}\n"

    entries: list[tuple[str, bytes]] = []
    for py_file in sorted(src_pkg_dir.rglob("*.py")):
        if "__pycache__" in py_file.parts:
            continue
        rel = py_file.relative_to(repo_root / "src").as_posix()
        entries.append((rel, py_file.read_bytes()))

    entries.extend(
        [
            (f"{dist_info}/METADATA", metadata_text.encode("utf-8")),
            (f"{dist_info}/WHEEL", wheel_meta_text.encode("utf-8")),
            (f"{dist_info}/LICENSE", license_bytes),
            (f"{dist_info}/top_level.txt", top_level_text.encode("utf-8")),
        ]
    )

    record_lines = [
        f"{arcname},{_record_hash(data)},{len(data)}" for arcname, data in entries
    ]
    record_arcname = f"{dist_info}/RECORD"
    record_lines.append(f"{record_arcname},,")
    record_bytes = ("\n".join(record_lines) + "\n").encode("utf-8")

    with zipfile.ZipFile(wheel_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for arcname, data in entries:
            _write_zip_bytes(zf, arcname, data)
        _write_zip_bytes(zf, record_arcname, record_bytes)

    return wheel_path


def build_fpkg(
    *,
    repo_root: Path = REPO_ROOT,
    output_dir: Path | None = None,
    copy_to: Path | None = None,
) -> Path:
    """Validate ``package.yml``, build Python wheels, and create the ``.fpkg`` archive."""
    manifest = load_package_manifest(repo_root)
    publisher_uid = manifest["publisher_uid"]
    uid = manifest["uid"]
    version = manifest["version"]

    dest_dir = output_dir or (repo_root / "dist")
    dest_dir.mkdir(parents=True, exist_ok=True)
    wheel_stage_dir = repo_root / "python"
    wheel_stage_dir.mkdir(parents=True, exist_ok=True)

    wheel_paths: list[Path] = []
    for pkg in manifest["package_content"]["python_packages"]:
        wheel_paths.append(
            build_wheel(pkg["name"], version, wheel_stage_dir, repo_root=repo_root)
        )

    fpkg_name = f"{publisher_uid}.{uid}-{version}.fpkg"
    fpkg_path = dest_dir / fpkg_name

    archive_files: list[tuple[str, Path]] = [
        (req_file, repo_root / req_file) for req_file in REQUIRED_ROOT_FILES
    ]

    icon_path = repo_root / "icon.png"
    if icon_path.is_file():
        archive_files.append(("icon.png", icon_path))

    for entry in manifest["package_content"]["transformers"]:
        name = entry["name"]
        fmx = repo_root / "transformers" / f"{name}.fmx"
        fmxj = repo_root / "transformers" / f"{name}.fmxj"
        src_path = fmx if fmx.is_file() else fmxj
        doc_path = repo_root / "transformers" / f"{name}.md"
        archive_files.append((f"transformers/{src_path.name}", src_path))
        archive_files.append((f"transformers/{doc_path.name}", doc_path))

    for wheel_path in wheel_paths:
        archive_files.append((f"python/{wheel_path.name}", wheel_path))

    with zipfile.ZipFile(fpkg_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for arcname, source_path in archive_files:
            _write_zip_bytes(zf, arcname, source_path.read_bytes())

    if copy_to is not None:
        copy_to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(fpkg_path, copy_to)

    return fpkg_path


def sha256_file(path: Path) -> str:
    """Return the lowercase hexadecimal SHA-256 digest for ``path``."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate package.yml and build the Mailwoman FME Package (.fpkg)."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=REPO_ROOT / "dist",
        help="Directory where the .fpkg archive will be written (default: dist/).",
    )
    parser.add_argument(
        "--copy-to",
        type=Path,
        default=None,
        help="Optional destination file path to copy the built .fpkg archive to.",
    )
    args = parser.parse_args(argv)

    fpkg_path = build_fpkg(output_dir=args.output_dir, copy_to=args.copy_to)
    digest = sha256_file(fpkg_path)
    print(f"Built {fpkg_path} ({fpkg_path.stat().st_size} bytes, sha256={digest})")
    if args.copy_to is not None:
        print(f"Copied verified archive to {args.copy_to}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
