from __future__ import annotations

import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
BACKUP_DIR = DATA_DIR / "backups"
BACKUP_KEEP = 5


def _ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)


def read_json(name: str, default: Any) -> Any:
    path = DATA_DIR / name
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(name: str, data: Any) -> None:
    """Atomares Schreiben + Backup-Rotation.

    Schreibt zuerst nach `<name>.tmp`, ruft fsync, dann os.replace -> atomar
    auf POSIX und seit Python 3.3 auch auf Windows. Vor dem Replace wird
    die bisherige Datei (falls vorhanden) als Backup mit Zeitstempel weggesichert.
    """
    _ensure_dirs()
    path = DATA_DIR / name
    tmp = path.with_suffix(path.suffix + ".tmp")

    payload = json.dumps(data, indent=2, ensure_ascii=False, sort_keys=False)
    with tmp.open("w", encoding="utf-8") as f:
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())

    if path.exists():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
        backup = BACKUP_DIR / f"{path.stem}_{stamp}{path.suffix}"
        shutil.copy2(path, backup)
        _rotate_backups(path.stem)

    os.replace(tmp, path)


def _rotate_backups(stem: str) -> None:
    files = sorted(
        BACKUP_DIR.glob(f"{stem}_*.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for old in files[BACKUP_KEEP:]:
        old.unlink(missing_ok=True)
