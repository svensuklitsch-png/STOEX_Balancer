from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.core import storage


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path, monkeypatch):
    data = tmp_path / "data"
    backups = data / "backups"
    monkeypatch.setattr(storage, "DATA_DIR", data)
    monkeypatch.setattr(storage, "BACKUP_DIR", backups)
    yield data


def test_read_returns_default_when_missing(isolated_data_dir):
    assert storage.read_json("foo.json", default={"x": 1}) == {"x": 1}


def test_write_then_read_roundtrip(isolated_data_dir):
    payload = {"hello": "welt", "n": 42, "list": [1, 2, 3]}
    storage.write_json("foo.json", payload)
    assert (isolated_data_dir / "foo.json").exists()
    assert storage.read_json("foo.json", default=None) == payload


def test_no_tmp_file_left_behind(isolated_data_dir):
    storage.write_json("foo.json", {"a": 1})
    tmps = list(isolated_data_dir.glob("*.tmp"))
    assert tmps == []


def test_backup_created_on_overwrite(isolated_data_dir):
    storage.write_json("foo.json", {"v": 1})
    storage.write_json("foo.json", {"v": 2})
    backups = list((isolated_data_dir / "backups").glob("foo_*.json"))
    assert len(backups) == 1
    assert json.loads(backups[0].read_text(encoding="utf-8")) == {"v": 1}


def test_backup_rotation_keeps_only_n(isolated_data_dir, monkeypatch):
    monkeypatch.setattr(storage, "BACKUP_KEEP", 3)
    for i in range(7):
        storage.write_json("foo.json", {"v": i})
    backups = list((isolated_data_dir / "backups").glob("foo_*.json"))
    assert len(backups) == 3


def test_unicode_preserved(isolated_data_dir):
    storage.write_json("foo.json", {"name": "Müller", "emoji-free": True})
    txt = (isolated_data_dir / "foo.json").read_text(encoding="utf-8")
    assert "Müller" in txt
