"""Tests for package.yml validation, .fmx structure, and .fpkg archive build."""

from __future__ import annotations

import importlib.util
import sys
import zipfile
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
BUILD_SCRIPT = REPO_ROOT / "scripts" / "build_fpkg.py"


def _load_build_module() -> Any:
    spec = importlib.util.spec_from_file_location("build_fpkg", BUILD_SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["build_fpkg"] = module
    spec.loader.exec_module(module)
    return module


def test_package_manifest_validates_cleanly() -> None:
    build_mod = _load_build_module()
    manifest = build_mod.load_package_manifest(REPO_ROOT)

    assert manifest["fpkg_version"] == 1
    assert manifest["publisher_uid"] == "mailwoman"
    assert manifest["uid"] == "mailwoman"
    assert manifest["version"] == "0.1.0"
    assert manifest["minimum_fme_build"] >= 23200
    assert manifest["package_content"]["transformers"] == [
        {"name": "MailwomanGeocoder", "version": 1}
    ]
    assert manifest["package_content"]["python_packages"] == [{"name": "mailwoman_fme"}]


def test_package_manifest_rejects_missing_fields() -> None:
    build_mod = _load_build_module()
    with pytest.raises(ValueError, match="missing required keys"):
        build_mod.validate_package_manifest({"uid": "mailwoman"}, repo_root=REPO_ROOT)


def test_fmx_declares_expected_ports_and_python_factory() -> None:
    fmx_text = (REPO_ROOT / "transformers" / "MailwomanGeocoder.fmx").read_text(encoding="utf-8")
    assert "TRANSFORMER_NAME: MailwomanGeocoder" in fmx_text
    assert "OUTPUT_TAGS: Output <Rejected>" in fmx_text
    assert "SYMBOL_NAME mailwoman_fme.transformer.MailwomanTransformer" in fmx_text
    assert "fme_rejection_code" in fmx_text


def test_build_fpkg_creates_valid_archive_and_wheel(tmp_path: Path) -> None:
    build_mod = _load_build_module()
    copy_target = tmp_path / "staged" / "mailwoman.mailwoman-0.1.0.fpkg"
    fpkg_path = build_mod.build_fpkg(
        repo_root=REPO_ROOT,
        output_dir=tmp_path / "dist",
        copy_to=copy_target,
    )

    assert fpkg_path.name == "mailwoman.mailwoman-0.1.0.fpkg"
    assert fpkg_path.is_file()
    assert copy_target.is_file()
    assert build_mod.sha256_file(fpkg_path) == build_mod.sha256_file(copy_target)

    with zipfile.ZipFile(fpkg_path, "r") as zf:
        names = set(zf.namelist())
        assert "package.yml" in names
        assert "README.md" in names
        assert "LICENSE" in names
        assert "transformers/MailwomanGeocoder.fmx" in names
        wheel_name = "python/mailwoman_fme-0.1.0-py3-none-any.whl"
        assert wheel_name in names

        wheel_bytes = zf.read(wheel_name)

    wheel_tmp = tmp_path / "extracted.whl"
    wheel_tmp.write_bytes(wheel_bytes)
    with zipfile.ZipFile(wheel_tmp, "r") as wf:
        wheel_entries = set(wf.namelist())
        assert "mailwoman_fme/__init__.py" in wheel_entries
        assert "mailwoman_fme/client.py" in wheel_entries
        assert "mailwoman_fme/feature.py" in wheel_entries
        assert "mailwoman_fme/transformer.py" in wheel_entries
        assert "mailwoman_fme-0.1.0.dist-info/METADATA" in wheel_entries
        assert "mailwoman_fme-0.1.0.dist-info/WHEEL" in wheel_entries
        assert "mailwoman_fme-0.1.0.dist-info/RECORD" in wheel_entries
        metadata = wf.read("mailwoman_fme-0.1.0.dist-info/METADATA").decode("utf-8")
        assert "Requires-Dist:" not in metadata
