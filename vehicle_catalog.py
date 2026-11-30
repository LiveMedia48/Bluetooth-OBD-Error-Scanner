#!/usr/bin/env python3
"""Read-only browser for the India vehicle catalogue."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

CATALOG_FILE = Path(__file__).resolve().parent / "data" / "vehicle_catalog.json"


def load_catalog() -> dict[str, Any]:
    with CATALOG_FILE.open(encoding="utf-8") as stream:
        payload = json.load(stream)
    if not isinstance(payload.get("categories"), dict):
        raise ValueError("Vehicle catalogue has no valid categories object")
    return payload


def list_categories() -> list[str]:
    return list(load_catalog()["categories"])


def list_makes(category: str | None = None) -> list[str]:
    catalog = load_catalog()
    categories = catalog["categories"]
    if category:
        key = category.strip().lower().replace("-", "_").replace(" ", "_")
        if key not in categories:
            raise ValueError(f"Unknown category: {category}")
        return sorted(categories[key], key=str.casefold)
    return sorted({make for group in categories.values() for make in group}, key=str.casefold)


def list_models(make: str, category: str | None = None) -> list[str]:
    catalog = load_catalog()
    categories = catalog["categories"]
    groups = categories
    if category:
        key = category.strip().lower().replace("-", "_").replace(" ", "_")
        if key not in categories:
            raise ValueError(f"Unknown category: {category}")
        groups = {key: categories[key]}
    matches = []
    for group in groups.values():
        for manufacturer, models in group.items():
            if manufacturer.casefold() == make.casefold():
                matches.extend(models)
    if not matches:
        raise ValueError(f"Manufacturer not found in selected category: {make}")
    return sorted(set(matches), key=str.casefold)


def find_vehicle(make: str, model: str, category: str | None = None) -> dict[str, str] | None:
    for group_name, group in load_catalog()["categories"].items():
        if category and group_name != category:
            continue
        for manufacturer, models in group.items():
            if manufacturer.casefold() == make.casefold():
                for item in models:
                    if item.casefold() == model.casefold():
                        return {"category": group_name, "make": manufacturer, "model": item}
    return None


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Browse Indian vehicle manufacturers and models.")
    parser.add_argument("--category", choices=list_categories())
    parser.add_argument("--make")
    args = parser.parse_args()
    if args.make:
        for model in list_models(args.make, args.category):
            print(model)
    else:
        for make in list_makes(args.category):
            print(make)
