"""Unit tests for offline model bundling/resolution (no paddle import)."""

import json
import os

import pytest

from epubconv import models_bundler as mb


@pytest.fixture
def fake_models(tmp_path, monkeypatch):
    """A fake installed-models dir with the two names the resolver wants."""
    base = tmp_path / "models"
    for name in (mb.DET_MODEL, mb.REC_MODEL):
        d = base / name
        d.mkdir(parents=True)
        (d / "inference.pdiparams").write_bytes(b"x")
        cfg = {
            "Global": {"model_name": name, "model_format": "PaddleOCR"},
            "InferenceEngine": {"engine": "paddle_static"},
            "LocalInferenceConfig": {},
        }
        (d / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    return base


def test_default_models_dir_uses_env_override(monkeypatch, tmp_path):
    target = tmp_path / "custom_models"
    monkeypatch.setenv("EPUBCONV_MODELS_DIR", str(target))
    assert mb.default_models_dir() == target


def test_resolve_none_when_missing(monkeypatch, tmp_path):
    monkeypatch.setenv("EPUBCONV_MODELS_DIR", str(tmp_path / "nope"))
    assert mb.resolve_model_dirs() is None


def test_resolve_found(fake_models, monkeypatch):
    monkeypatch.setenv("EPUBCONV_MODELS_DIR", str(fake_models))
    result = mb.resolve_model_dirs()
    assert result is not None
    assert result["det_name"] == mb.DET_MODEL
    assert result["rec_name"] == mb.REC_MODEL
    assert result["det_dir"] == str(fake_models / mb.DET_MODEL)
    assert result["rec_dir"] == str(fake_models / mb.REC_MODEL)


def test_bundle_copies_models(fake_models, tmp_path, monkeypatch):
    monkeypatch.setattr(mb, "_paddlex_source", lambda: fake_models)
    target = tmp_path / "bundled"
    out = mb.bundle_models(target)
    assert out == target
    for name in (mb.DET_MODEL, mb.REC_MODEL):
        assert (target / name / "inference.pdiparams").exists()


def test_bundle_idempotent(fake_models, tmp_path, monkeypatch):
    monkeypatch.setattr(mb, "_paddlex_source", lambda: fake_models)
    target = tmp_path / "bundled"
    mb.bundle_models(target)
    stamp = (target / mb.DET_MODEL / "inference.pdiparams").stat().st_mtime_ns
    mb.bundle_models(target)
    assert (target / mb.DET_MODEL / "inference.pdiparams").stat().st_mtime_ns == stamp