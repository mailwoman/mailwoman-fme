"""Tests for Mailwoman FME Hub starter workspace template (.fmwt) build and validation."""

from __future__ import annotations

import importlib.util
import sys
import zipfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
BUILD_FMWT_SCRIPT = REPO_ROOT / "scripts" / "build_fmwt.py"


def _load_fmwt_module() -> Any:
    spec = importlib.util.spec_from_file_location("build_fmwt", BUILD_FMWT_SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["build_fmwt"] = module
    spec.loader.exec_module(module)
    return module


def test_build_fmwt_creates_deterministic_valid_archive(tmp_path: Path) -> None:
    fmwt_mod = _load_fmwt_module()
    copy_target = tmp_path / "staged" / fmwt_mod.FMWT_FILENAME

    out1 = fmwt_mod.build_fmwt(
        repo_root=REPO_ROOT,
        output_dir=tmp_path / "run1",
        copy_to=copy_target,
    )
    out2 = fmwt_mod.build_fmwt(
        repo_root=REPO_ROOT,
        output_dir=tmp_path / "run2",
    )

    assert out1.name == "Mailwoman - Offline Address Geocoding.fmwt"
    assert out1.is_file()
    assert copy_target.is_file()
    assert fmwt_mod.sha256_file(out1) == fmwt_mod.sha256_file(out2)
    assert fmwt_mod.sha256_file(out1) == fmwt_mod.sha256_file(copy_target)

    with zipfile.ZipFile(out1, "r") as zf:
        assert set(zf.namelist()) == {
            "Mailwoman - Offline Address Geocoding.fmw",
            "templateInfo.xml",
            "canvas_preview.png",
        }
        fmw = zf.read("Mailwoman - Offline Address Geocoding.fmw").decode("utf-8")
        assert 'NAME="sister-software.mailwoman"' in fmw
        assert 'VERSION="0.1.0"' in fmw
        assert 'TYPE="sister-software.mailwoman.MailwomanGeocoder"' in fmw
        assert 'CATEGORY="Integrations"' in fmw
        assert "SYMBOL_NAME mailwoman_fme.transformer.MailwomanTransformer" in fmw

        info = zf.read("templateInfo.xml").decode("utf-8")
        assert "<string>Integrations</string>" in info
        assert "<string>Mailwoman: Offline Address Geocoding</string>" in info
