#!/usr/bin/env python3
"""Validate a community DTC JSON pack before contribution."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dtc_database import validate_pack

parser = argparse.ArgumentParser(description="Validate a community OBD DTC JSON pack")
parser.add_argument("file", help="Path to the JSON contribution pack")
args = parser.parse_args()
errors = validate_pack(args.file)
if errors:
    print("INVALID PACK")
    for error in errors:
        print(f"- {error}")
    raise SystemExit(1)
print("Pack structure is valid. This does not verify technical accuracy; sources still require review.")
