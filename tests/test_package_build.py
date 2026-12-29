"""Tests for package.yml validation, .fmx structure, and .fpkg archive build."""

from __future__ import annotations

import importlib.util
import shutil
import sys
import zipfile
from copy import deepcopy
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


def _copy_minimal_package_tree(dest: Path) -> Path:
    """Copy the minimal package files needed to test validation failure modes."""
    dest.mkdir(parents=True, exist_ok=True)
    for filename in ("package.yml", "README.md", "CHANGES.md", "LICENSE"):
        shutil.copy2(REPO_ROOT / filename, dest / filename)
    shutil.copytree(REPO_ROOT / "transformers", dest / "transformers")
    shutil.copytree(REPO_ROOT / "src", dest / "src")
    return dest


def test_package_manifest_validates_cleanly() -> None:
    build_mod = _load_build_module()
    manifest = build_mod.load_package_manifest(REPO_ROOT)

    assert set(manifest.keys()) == set(build_mod.REQUIRED_MANIFEST_KEYS)
    assert manifest["fpkg_version"] == 1
    assert manifest["publisher_uid"] == "sister-software"
    assert manifest["uid"] == "mailwoman"
    assert manifest["version"] == "0.1.0"
    assert manifest["minimum_fme_build"] >= 23200
    assert manifest["author"]["name"] == "Teffen Ellis"
    assert manifest["package_content"]["transformers"] == [{"name": "MailwomanGeocoder", "version": 1}]
    assert manifest["package_content"]["python_packages"] == [{"name": "mailwoman_fme"}]


def test_package_manifest_rejects_missing_and_unexpected_fields() -> None:
    build_mod = _load_build_module()
    with pytest.raises(ValueError, match="missing required keys"):
        build_mod.validate_package_manifest({"uid": "mailwoman"}, repo_root=REPO_ROOT)

    valid = build_mod.load_package_manifest(REPO_ROOT)
    for forbidden_key, value in (("homepage", "https://mailwoman.post"), ("license", "MIT")):
        mutated = deepcopy(valid)
        mutated[forbidden_key] = value
        with pytest.raises(ValueError, match="unexpected keys"):
            build_mod.validate_package_manifest(mutated, repo_root=REPO_ROOT)


def test_package_manifest_rejects_missing_changes_and_transformer_docs(tmp_path: Path) -> None:
    build_mod = _load_build_module()
    pkg_dir = _copy_minimal_package_tree(tmp_path / "pkg")
    (pkg_dir / "CHANGES.md").unlink()
    with pytest.raises(FileNotFoundError, match="CHANGES.md"):
        build_mod.load_package_manifest(pkg_dir)

    pkg_dir2 = _copy_minimal_package_tree(tmp_path / "pkg2")
    (pkg_dir2 / "transformers" / "MailwomanGeocoder.md").unlink()
    with pytest.raises(FileNotFoundError, match="MailwomanGeocoder.md"):
        build_mod.load_package_manifest(pkg_dir2)


def test_package_manifest_rejects_unqualified_transformer_name(tmp_path: Path) -> None:
    build_mod = _load_build_module()
    pkg_dir = _copy_minimal_package_tree(tmp_path / "pkg")
    fmx_path = pkg_dir / "transformers" / "MailwomanGeocoder.fmx"
    fmx_path.write_text(
        fmx_path.read_text(encoding="utf-8").replace(
            "TRANSFORMER_NAME: sister-software.mailwoman.MailwomanGeocoder",
            "TRANSFORMER_NAME: MailwomanGeocoder",
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="TRANSFORMER_NAME must be"):
        build_mod.load_package_manifest(pkg_dir)


def test_fmx_and_transformer_docs_conform_to_fpkg_spec() -> None:
    fmx_text = (REPO_ROOT / "transformers" / "MailwomanGeocoder.fmx").read_text(encoding="utf-8")
    assert "TRANSFORMER_NAME: sister-software.mailwoman.MailwomanGeocoder" in fmx_text
    assert "VERSION: 1" in fmx_text
    assert "OUTPUT_TAGS: Output <Rejected>" in fmx_text
    assert "SYMBOL_NAME mailwoman_fme.transformer.MailwomanTransformer" in fmx_text
    assert "fme_rejection_code" in fmx_text

    tx_doc = (REPO_ROOT / "transformers" / "MailwomanGeocoder.md").read_text(encoding="utf-8")
    assert tx_doc.strip()
    assert not tx_doc.lstrip().startswith("#")

    changes_text = (REPO_ROOT / "CHANGES.md").read_text(encoding="utf-8")
    assert "## 0.1.0" in changes_text


def test_build_fpkg_creates_valid_archive_and_wheel(tmp_path: Path) -> None:
    build_mod = _load_build_module()
    copy_target = tmp_path / "staged" / "sister-software.mailwoman-0.1.0.fpkg"
    fpkg_path = build_mod.build_fpkg(
        repo_root=REPO_ROOT,
        output_dir=tmp_path / "dist",
        copy_to=copy_target,
    )

    assert fpkg_path.name == "sister-software.mailwoman-0.1.0.fpkg"
    assert fpkg_path.is_file()
    assert copy_target.is_file()
    assert build_mod.sha256_file(fpkg_path) == build_mod.sha256_file(copy_target)

    wheel_name = "python/mailwoman_fme-0.1.0-py3-none-any.whl"
    expected_entries = {
        "package.yml",
        "README.md",
        "CHANGES.md",
        "icon.png",
        "transformers/MailwomanGeocoder.fmx",
        "transformers/MailwomanGeocoder.md",
        wheel_name,
    }

    with zipfile.ZipFile(fpkg_path, "r") as zf:
        names = set(zf.namelist())
        assert names == expected_entries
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
        assert "mailwoman_fme-0.1.0.dist-info/LICENSE" in wheel_entries
        assert "mailwoman_fme-0.1.0.dist-info/RECORD" in wheel_entries
        metadata = wf.read("mailwoman_fme-0.1.0.dist-info/METADATA").decode("utf-8")
        assert "Requires-Dist:" not in metadata
