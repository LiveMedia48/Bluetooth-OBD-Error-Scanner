#!/usr/bin/env python3
"""Optional broad DTC lookup from the MIT-licensed Wal33D/dtc-database project.

The SQLite file is downloaded on first lookup and cached locally. Network access is
needed once; if unavailable, the scanner continues with its built-in JSON pack.
This database supplies code descriptions/manufacturer labels, not model-year-specific
service procedures or proof that a code applies to a selected vehicle.
"""
from __future__ import annotations

import os
import sqlite3
import tempfile
import urllib.error
import urllib.request
from contextlib import closing
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "data" / "external" / "dtc_codes.db"
DB_URL = "https://raw.githubusercontent.com/Wal33D/dtc-database/main/data/dtc_codes.db"
USER_AGENT = "LiveMedia48-Bluetooth-OBD-Error-Scanner/1.0"


def _connect_readonly(path: Path, timeout: float = 5.0) -> sqlite3.Connection:
    """Open a SQLite database read-only using a correctly escaped file URI."""
    uri = path.resolve().as_uri() + "?mode=ro"
    return sqlite3.connect(uri, uri=True, timeout=timeout)


def _valid_database(path: Path) -> bool:
    try:
        with closing(_connect_readonly(path)) as conn:
            row = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='dtc_definitions'"
            ).fetchone()
            if not row:
                return False
            count = conn.execute("SELECT COUNT(*) FROM dtc_definitions").fetchone()[0]
            return count > 1000
    except (sqlite3.Error, OSError, ValueError):
        return False


def ensure_database(timeout: int = 45) -> Path | None:
    """Return local database path; download once if missing or invalid."""
    if _valid_database(DB_PATH):
        return DB_PATH
    try:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        request = urllib.request.Request(DB_URL, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                return None
            fd, temp_name = tempfile.mkstemp(
                prefix="dtc-", suffix=".db", dir=str(DB_PATH.parent)
            )
            os.close(fd)
            temp_path = Path(temp_name)
            try:
                with open(temp_path, "wb") as target:
                    while True:
                        chunk = response.read(1024 * 128)
                        if not chunk:
                            break
                        target.write(chunk)
                if not _valid_database(temp_path):
                    return None
                os.replace(temp_path, DB_PATH)
            finally:
                if temp_path.exists():
                    temp_path.unlink()
        return DB_PATH
    except (OSError, sqlite3.Error, urllib.error.URLError, TimeoutError, ValueError):
        return None


def _manufacturer_key(make: str | None) -> str | None:
    if not make:
        return None
    aliases = {
        "MARUTI SUZUKI": "SUZUKI",
        "MARUTI": "SUZUKI",
        "TATA MOTORS": "TATA",
        "MAHINDRA & MAHINDRA": "MAHINDRA",
        "VW": "VOLKSWAGEN",
        "MERCEDES BENZ": "MERCEDES_BENZ",
    }
    key = " ".join(make.strip().upper().replace("-", " ").split())
    return aliases.get(key, key)


def lookup_external_code(code: str, make: str | None = None) -> dict[str, Any] | None:
    """Return broad code definition, preferring manufacturer then generic."""
    path = ensure_database()
    if path is None:
        return None
    normalized = code.strip().upper()
    manufacturer = _manufacturer_key(make)
    try:
        with closing(_connect_readonly(path, timeout=5)) as conn:
            conn.row_factory = sqlite3.Row
            if manufacturer:
                row = conn.execute(
                    "SELECT code, manufacturer, description, type, is_generic FROM dtc_definitions "
                    "WHERE code=? AND manufacturer=? AND locale='en' LIMIT 1",
                    (normalized, manufacturer),
                ).fetchone()
                if row:
                    return dict(row)
            row = conn.execute(
                "SELECT code, manufacturer, description, type, is_generic FROM dtc_definitions "
                "WHERE code=? AND manufacturer='GENERIC' AND locale='en' LIMIT 1",
                (normalized,),
            ).fetchone()
            if row:
                return dict(row)
            # If no generic record exists and no make was selected, expose one
            # available manufacturer definition but clearly label its source.
            if not manufacturer:
                row = conn.execute(
                    "SELECT code, manufacturer, description, type, is_generic FROM dtc_definitions "
                    "WHERE code=? AND locale='en' ORDER BY is_generic DESC LIMIT 1",
                    (normalized,),
                ).fetchone()
                return dict(row) if row else None
    except (sqlite3.Error, OSError, ValueError):
        return None
    return None
