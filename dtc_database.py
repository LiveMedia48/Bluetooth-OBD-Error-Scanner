#!/usr/bin/env python3
"""Extensible JSON DTC database loader for the Bluetooth OBD Error Scanner."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
BUILTIN_FILE = ROOT / "data" / "dtc_database.json"
COMMUNITY_DIR = ROOT / "community_db"


def _valid_code(code: str) -> bool:
    return bool(re.fullmatch(r"[PCBU][0-3][0-9A-F]{3}", str(code).upper()))


def load_database() -> tuple[dict[str, list[dict[str, Any]]], list[str]]:
    """Load built-in and community packs; invalid records are skipped with warnings."""
    database: dict[str, list[dict[str, Any]]] = {}
    warnings: list[str] = []
    files = [BUILTIN_FILE]
    if COMMUNITY_DIR.exists():
        files.extend(sorted(COMMUNITY_DIR.glob("*.json")))

    for file_path in files:
        if not file_path.exists():
            continue
        try:
            payload = json.loads(file_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            warnings.append(f"{file_path.name}: cannot read JSON ({exc})")
            continue

        records = payload.get("codes", []) if isinstance(payload, dict) else []
        if not isinstance(records, list):
            warnings.append(f"{file_path.name}: 'codes' must be an array")
            continue

        for index, record in enumerate(records):
            label = f"{file_path.name} record {index + 1}"
            if not isinstance(record, dict):
                warnings.append(f"{label}: record must be an object")
                continue
            code = str(record.get("code", "")).upper().strip()
            if not _valid_code(code):
                warnings.append(f"{label}: invalid DTC code {code!r}")
                continue
            if not isinstance(record.get("description"), str) or not record["description"].strip():
                warnings.append(f"{label}: description is required")
                continue
            normalized = dict(record)
            normalized["code"] = code
            scope = normalized.get("vehicle_scope")
            if scope is None:
                scope = {"market": ["IN"], "make": ["*"], "model": ["*"], "year": ["*"], "engine": ["*"]}
            if not isinstance(scope, dict):
                warnings.append(f"{label}: vehicle_scope must be an object")
                continue
            normalized["vehicle_scope"] = scope
            normalized.setdefault("verification_status", "community_review_required")
            normalized.setdefault("source", [])
            database.setdefault(code, []).append(normalized)
    return database, warnings


def lookup_code(code: str, make: str | None = None, model: str | None = None,
                year: str | int | None = None, engine: str | None = None,
                market: str = "IN") -> list[dict[str, Any]]:
    """Return generic and matching vehicle-specific records; never infer a match."""
    database, _ = load_database()
    records = database.get(code.upper().strip(), [])
    matched = []
    requested = {"market": market, "make": make, "model": model,
                 "year": str(year) if year is not None else None, "engine": engine}
    for item in records:
        scope = item.get("vehicle_scope", {})
        if not isinstance(scope, dict):
            continue
        applicable = True
        for field, value in requested.items():
            if value is None:
                continue
            allowed = scope.get(field, ["*"])
            if isinstance(allowed, str):
                allowed = [allowed]
            if not isinstance(allowed, list):
                applicable = False
                break
            normalized_allowed = [str(x).casefold() for x in allowed]
            if "*" not in normalized_allowed and value.casefold() not in normalized_allowed:
                applicable = False
                break
        if applicable:
            matched.append(item)
    # Exact vehicle-specific records first, then generic wildcard records.
    def specificity(item):
        scope = item.get("vehicle_scope", {})
        if not isinstance(scope, dict):
            return 0
        return sum(1 for field in ("make", "model", "year", "engine") if scope.get(field, ["*"]) not in (["*"], "*"))
    return sorted(matched, key=specificity, reverse=True)


def validate_pack(path: str | Path) -> list[str]:
    """Validate a contribution pack without installing it."""
    file_path = Path(path)
    errors: list[str] = []
    try:
        payload = json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"Cannot read JSON: {exc}"]
    if not isinstance(payload, dict):
        return ["Top-level JSON must be an object"]
    if not isinstance(payload.get("pack_name"), str) or not payload["pack_name"].strip():
        errors.append("pack_name is required")
    if not isinstance(payload.get("codes"), list):
        errors.append("codes must be an array")
        return errors
    for i, item in enumerate(payload["codes"], 1):
        if not isinstance(item, dict):
            errors.append(f"codes[{i}]: must be an object")
            continue
        if not _valid_code(item.get("code", "")):
            errors.append(f"codes[{i}]: invalid code")
        if not isinstance(item.get("description"), str) or not item["description"].strip():
            errors.append(f"codes[{i}]: description is required")
        scope = item.get("vehicle_scope", {})
        if not isinstance(scope, dict):
            errors.append(f"codes[{i}]: vehicle_scope must be an object")
        if not isinstance(item.get("source", []), list):
            errors.append(f"codes[{i}]: source must be an array")
    return errors
