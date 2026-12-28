#!/usr/bin/env python3
"""Validate package.yml and build a Safe Software FME Package (.fpkg) archive."""

from __future__ import annotations

import argparse
import base64
import hashlib
import shutil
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
    "package_content",
)


def validate_package_manifest(
    manifest: dict[str, Any],
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    """Validate ``package.yml`` against the Safe Software FME Package v1 schema."""
    if not isinstance(manifest, dict):
        raise ValueError("package.yml must parse to a YAML mapping")

    missing = [key for key in REQUIRED_MANIFEST_KEYS if key not in manifest]
    if missing:
        raise ValueError(f"package.yml is missing required keys: {', '.join(missing)}")

    if manifest["fpkg_version"] != 1:
        raise ValueError(f"fpkg_version must be 1, got {manifest['fpkg_version']!r}")

    for str_key in ("uid", "publisher_uid", "name", "description", "version"):
        val = manifest[str_key]
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"package.yml field {str_key!r} must be a non-empty string")

    min_build = manifest["minimum_fme_build"]
    if isinstance(min_build, bool) or not isinstance(min_build, int) or min_build <= 0:
        raise ValueError("minimum_fme_build must be a positive integer")

    content = manifest["package_content"]
    if not isinstance(content, dict):
        raise ValueError("package_content must be a mapping")

    transformers = content.get("transformers")
    if not isinstance(transformers, list) or not transformers:
        raise ValueError("package_content.transformers must be a non-empty list")

    for entry in transformers:
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            raise ValueError("each transformer entry must define a string 'name'")
        if isinstance(entry.get("version"), bool) or not isinstance(entry.get("version"), int):
            raise ValueError(f"transformer {entry['name']!r} must define an integer 'version'")
        fmx_path = repo_root / "transformers" / f"{entry['name']}.fmx"
        fmxj_path = repo_root / "transformers" / f"{entry['name']}.fmxj"
        if not fmx_path.is_file() and not fmxj_path.is_file():
            raise FileNotFoundError(
                f"declared transformer {entry['name']!r} not found under transformers/"
            )

    py_packages = content.get("python_packages")
    if not isinstance(py_packages, list) or not py_packages:
        raise ValueError("package_content.python_packages must be a non-empty list")

    for pkg in py_packages:
        if not isinstance(pkg, dict) or not isinstance(pkg.get("name"), str) or not pkg["name"]:
            raise ValueError("each python_packages entry must define a non-empty string 'name'")
        pkg_dir = repo_root / "src" / pkg["name"]
        if not pkg_dir.is_dir():
            raise FileNotFoundError(
                f"declared python package {pkg['name']!r} not found at {pkg_dir}"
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
        ("package.yml", repo_root / "package.yml"),
        ("README.md", repo_root / "README.md"),
        ("LICENSE", repo_root / "LICENSE"),
    ]

    for entry in manifest["package_content"]["transformers"]:
        name = entry["name"]
        fmx = repo_root / "transformers" / f"{name}.fmx"
        fmxj = repo_root / "transformers" / f"{name}.fmxj"
        src_path = fmx if fmx.is_file() else fmxj
        archive_files.append((f"transformers/{src_path.name}", src_path))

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
