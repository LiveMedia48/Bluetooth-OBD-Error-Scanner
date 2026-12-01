#!/usr/bin/env python3
"""Bluetooth OBD-II ELM327 scanner core.

The Bluetooth adapter must first be paired by the operating system and exposed
as a serial port (Windows COMx, Linux /dev/rfcommX, or a Termux-accessible
RFCOMM device). This module does not claim to pair every Android device itself.
"""
from __future__ import annotations

import argparse
import re
import sys
import time
from typing import Optional

from dtc_database import lookup_code
from external_dtc_database import lookup_external_code
from vehicle_catalog import list_categories, list_makes, list_models, find_vehicle

try:
    import serial
except ImportError:
    serial = None

try:
    from serial.tools import list_ports
except ImportError:
    list_ports = None

# SAE J2012 powertrain DTC descriptions. This is a starter subset; unknown
# codes are still displayed and must not be guessed.
DTC_DESCRIPTIONS = {
    "P0100": ("Mass or Volume Air Flow Circuit", "Inspect the MAF wiring and connector; check for intake leaks and test the MAF sensor before replacing it."),
    "P0101": ("Mass or Volume Air Flow Circuit Range/Performance", "Check the air filter, intake duct leaks, MAF contamination and wiring. Confirm readings before replacing parts."),
    "P0115": ("Engine Coolant Temperature Sensor 1 Circuit", "Check coolant level only when safe and cold, then inspect ECT sensor wiring, connector and sensor resistance."),
    "P0118": ("Engine Coolant Temperature Sensor 1 Circuit High", "Inspect for an open circuit, loose connector or damaged ECT wiring; test the sensor and circuit."),
    "P0128": ("Coolant Thermostat (Coolant Temperature Below Thermostat Regulating Temperature)", "Check coolant level and temperature data; test the thermostat and ECT sensor before replacement."),
    "P0130": ("O2 Sensor Circuit (Bank 1 Sensor 1)", "Inspect oxygen-sensor wiring and exhaust leaks; verify sensor signals and heater power."),
    "P0171": ("System Too Lean (Bank 1)", "Check intake/vacuum leaks, fuel pressure, MAF readings and exhaust leaks. Diagnose before changing sensors."),
    "P0172": ("System Too Rich (Bank 1)", "Check MAF readings, fuel pressure, injectors and purge system; confirm fuel trims."),
    "P0300": ("Random/Multiple Cylinder Misfire Detected", "Check misfire counters, spark plugs, coils, injectors and compression. Avoid heavy driving if the engine is shaking."),
    "P0301": ("Cylinder 1 Misfire Detected", "Inspect cylinder 1 spark plug, ignition coil, injector and compression; swap-test components only where appropriate."),
    "P0302": ("Cylinder 2 Misfire Detected", "Inspect cylinder 2 spark plug, ignition coil, injector and compression."),
    "P0303": ("Cylinder 3 Misfire Detected", "Inspect cylinder 3 spark plug, ignition coil, injector and compression."),
    "P0304": ("Cylinder 4 Misfire Detected", "Inspect cylinder 4 spark plug, ignition coil, injector and compression."),
    "P0420": ("Catalyst System Efficiency Below Threshold (Bank 1)", "Check exhaust leaks, misfires, fuel trims and upstream/downstream O2 sensor data before condemning the catalytic converter."),
    "P0440": ("Evaporative Emission System", "Inspect fuel cap, EVAP hoses, purge/vent valves and system leaks; perform an EVAP leak test."),
    "P0455": ("Evaporative Emission System Leak Detected (Gross Leak)", "Check the fuel cap and EVAP hoses; use a smoke test to locate larger leaks."),
    "P0500": ("Vehicle Speed Sensor", "Inspect vehicle-speed sensor wiring/connectors and compare wheel-speed or transmission data with scan data."),
    "P0562": ("System Voltage Low", "Test battery state, charging voltage, alternator output, terminals and grounds."),
    "P0700": ("Transmission Control System (MIL Request)", "This is a general transmission warning. Read manufacturer-specific transmission-module codes with a capable scanner."),
}

def decode_dtc_bytes(data: bytes) -> list[str]:
    """Decode ISO 15031/SAE two-byte DTC pairs from an ELM response."""
    codes: list[str] = []
    # ELM output may contain headers/spaces; caller strips protocol text.
    values = list(data)
    for i in range(0, len(values) - 1, 2):
        a, b = values[i], values[i + 1]
        if a == 0 and b == 0:
            continue
        prefix = "PCBU"[(a >> 6) & 0x03]
        digit1 = (a >> 4) & 0x03
        code = f"{prefix}{digit1:X}{a & 0x0F:X}{b:02X}"
        if re.fullmatch(r"[PCBU][0-3][0-9A-F]{3}", code):
            codes.append(code)
    return codes

def clean_hex_response(response: str) -> bytes:
    text = response.upper().replace("SEARCHING...", "").replace("BUS INIT: OK", "")
    text = re.sub(r"\b(?:[0-9A-F]{3,8})\b", " ", text) if False else text
    # Remove ELM prompts, spaces and non-hex protocol messages.
    text = text.replace(">", " ")
    tokens = re.findall(r"(?<![A-Z])[0-9A-F]{2}(?![A-Z])", text)
    return bytes(int(token, 16) for token in tokens)

class ELM327:
    def __init__(self, port: str, baudrate: int = 38400, timeout: float = 2.0):
        if serial is None:
            raise RuntimeError(
                "pyserial module could not be imported. Try: "
                "python -m pip install --force-reinstall pyserial"
            )
        import os as _os
        if port and not port.upper().startswith("COM") and not _os.path.exists(port):
            raise RuntimeError(
                f"Port '{port}' does not exist on this system.\n"
                "  -> Android/Termux: /dev/rfcomm0 needs root to create.\n"
                "  -> Linux: sudo rfcomm bind 0 <MAC> 1\n"
                "  -> Windows: Device Manager -> COM ports"
            )
        try:
            self.connection = serial.Serial(
                port, baudrate=baudrate, timeout=timeout, write_timeout=timeout
            )
        except serial.SerialException as e:
            raise RuntimeError(f"could not open port '{port}': {e}") from e

    def close(self) -> None:
        if self.connection and self.connection.is_open:
            self.connection.close()

    def command(self, command: str, wait: float = 0.25) -> str:
        self.connection.reset_input_buffer()
        self.connection.write((command + "\r").encode("ascii"))
        self.connection.flush()
        time.sleep(wait)
        return self.connection.read_until(b">").decode("ascii", errors="replace").strip()

    def initialize(self) -> None:
        for cmd in ("ATZ", "ATE0", "ATL0", "ATS0", "ATH0", "ATSP0"):
            response = self.command(cmd, 1.0 if cmd == "ATZ" else 0.25)
            if "?" in response:
                raise RuntimeError(f"Adapter did not accept {cmd}: {response}")

    def identify_adapter(self) -> dict[str, str]:
        """Read standard ELM identification and protocol information."""
        info = {}
        for key, command in (("adapter", "ATI"), ("description", "AT@1"), ("protocol", "ATDP"), ("protocol_number", "ATDPN")):
            try:
                value = self.command(command, 0.4).replace(">", "").strip()
                info[key] = value or "Not reported"
            except Exception:
                info[key] = "Not available"
        return info

    def read_dtcs(self) -> tuple[list[str], str]:
        response = self.command("03", 1.0)
        if "NODATA" in response.upper():
            return [], response
        raw = clean_hex_response(response)
        # 43 is the positive response to mode 03. Ignore bytes before it.
        try:
            start = raw.index(0x43) + 1
            raw = raw[start:]
        except ValueError:
            if "UNABLE TO CONNECT" in response.upper() or "CAN ERROR" in response.upper():
                raise RuntimeError(f"Vehicle did not respond to DTC request: {response}")
            return [], response
        return decode_dtc_bytes(raw), response

    def read_vin(self) -> Optional[str]:
        response = self.command("0902", 1.5)
        # VIN response payload starts with 49 02; ASCII bytes follow.
        raw = clean_hex_response(response)
        try:
            start = next(i for i in range(len(raw) - 1) if raw[i:i+2] == b"\x49\x02") + 2
        except StopIteration:
            return None
        vin = bytes(x for x in raw[start:] if 0x20 <= x <= 0x7E).decode("ascii", errors="ignore")
        vin = re.sub(r"[^A-HJ-NPR-Z0-9]", "", vin)
        return vin[:17] if len(vin) >= 17 else None

def show_ports() -> None:
    if list_ports is None:
        print("Install pyserial first: python -m pip install -r requirements.txt")
        return
    ports = list(list_ports.comports())
    if not ports:
        print("No serial ports found. Pair the OBD adapter in Bluetooth settings first.")
        return
    print("Available serial ports:")
    for p in ports:
        print(f"  {p.device}  {p.description}")

def auto_connect(baudrate: int) -> tuple[Optional[ELM327], Optional[str]]:
    """Try OS-visible serial ports and accept the first responding ELM adapter."""
    if list_ports is None:
        print("Bluetooth adapter not detected: install pyserial first.")
        return None, None
    ports = list(list_ports.comports())
    if not ports:
        print("Bluetooth OBD adapter not found. Pair it in Bluetooth settings, then expose its SPP serial port.")
        return None, None
    print("Searching available serial ports for an OBD adapter...")
    for item in ports:
        candidate = item.device
        print(f"Checking {candidate} ({item.description})...")
        test = None
        try:
            test = ELM327(candidate, baudrate, timeout=1.2)
            test.initialize()
            identity = test.command("ATI", 0.5)
            if "ELM" in identity.upper() or "OBD" in identity.upper():
                print(f"OBD adapter detected on {candidate}: {identity}")
                return test, candidate
            test.close()
        except Exception:
            if test:
                test.close()
    print("No responding ELM327-compatible adapter found.")
    print("Pair the adapter first and check that its Bluetooth SPP serial port is available.")
    return None, None

def main() -> int:
    parser = argparse.ArgumentParser(description="Read OBD-II fault codes from a paired Bluetooth ELM327 adapter.")
    parser.add_argument("--port", help="Serial port, e.g. COM5 or /dev/rfcomm0")
    parser.add_argument("--baud", type=int, default=38400, help="Serial baud rate (default: 38400)")
    parser.add_argument("--list-ports", action="store_true", help="List serial ports and exit")
    parser.add_argument("--auto-connect", action="store_true", help="Search visible serial ports for a Bluetooth OBD adapter")
    parser.add_argument("--clear", action="store_true", help="Request Mode 04 clear after scan; requires typing CLEAR")
    parser.add_argument("--list-makes", action="store_true", help="List manufacturers in the India vehicle catalogue")
    parser.add_argument("--list-models", metavar="MAKE", help="List catalogue models for a manufacturer")
    parser.add_argument("--category", choices=list_categories(), help="Vehicle category for catalogue filtering")
    parser.add_argument("--make", help="Vehicle manufacturer, e.g. Bajaj")
    parser.add_argument("--model", help="Vehicle model, e.g. Pulsar NS200")
    parser.add_argument("--year", help="Vehicle model/manufacture year")
    parser.add_argument("--engine", help="Engine/fuel variant for exact database matching")
    args = parser.parse_args()
    if args.list_makes:
        for make_name in list_makes(args.category): print(make_name)
        return 0
    if args.list_models:
        try:
            for model_name in list_models(args.list_models, args.category): print(model_name)
            return 0
        except ValueError as exc:
            parser.error(str(exc))
    if args.model and not args.make:
        parser.error("--model requires --make")
    if args.make and args.model and not find_vehicle(args.make, args.model, args.category):
        print("Warning: vehicle is not in the starter catalogue; no vehicle-specific database match will be assumed.")
    if args.list_ports:
        show_ports()
        return 0
    scanner = None
    try:
        if args.port:
            print(f"Connecting to Bluetooth OBD adapter on {args.port}...")
            scanner = ELM327(args.port, args.baud)
            scanner.initialize()
        else:
            scanner, detected_port = auto_connect(args.baud)
            if scanner is None:
                print("Scan stopped: connect/pair the Bluetooth OBD adapter, then run again.")
                return 2
        print("Bluetooth OBD adapter connected.")
        adapter_info = scanner.identify_adapter()
        print("\n=== ADAPTER INFORMATION ===")
        print(f"Adapter: {adapter_info.get('adapter', 'Unknown')}")
        print(f"Description: {adapter_info.get('description', 'Unknown')}")
        print(f"OBD protocol: {adapter_info.get('protocol', 'Unknown')} ({adapter_info.get('protocol_number', 'Unknown')})")
        print("\nRequesting vehicle data...")
        vin = scanner.read_vin()
        print(f"VIN: {vin if vin else 'Not provided by vehicle/adapter'}")
        codes, raw = scanner.read_dtcs()
        from obd_services import read_dtc_mode, read_supported_live_data, read_freeze_frame, clear_dtcs
        pending_codes, pending_raw = read_dtc_mode(scanner, "pending")
        permanent_codes, permanent_raw = read_dtc_mode(scanner, "permanent")
        print("\n=== PENDING DTCs (MODE 07) ===")
        print(", ".join(pending_codes) if pending_codes else f"No pending codes returned: {pending_raw}")
        print("\n=== PERMANENT DTCs (MODE 0A) ===")
        print(", ".join(permanent_codes) if permanent_codes else f"No permanent codes returned: {permanent_raw}")
        print("\n=== LIVE DATA (SUPPORTED MODE 01 PIDs) ===")
        try:
            live_data = read_supported_live_data(scanner)
            for pid, (label, value, _raw_response) in live_data.items():
                print(f"{label}: {value if value is not None else 'Unavailable'} (PID 0x{pid:02X})")
            if not live_data:
                print("No supported standard live PIDs were returned.")
        except Exception as exc:
            print(f"Live data unavailable: {exc}")
        print("\n=== FREEZE FRAME (MODE 02, FRAME 0) ===")
        try:
            freeze = read_freeze_frame(scanner, 0)
            for pid, (label, value, _raw_response) in freeze.items():
                print(f"{label}: {value if value is not None else 'Unavailable'} (PID 0x{pid:02X})")
            if not freeze:
                print("No freeze-frame data was returned for frame 0.")
        except Exception as exc:
            print(f"Freeze-frame data unavailable: {exc}")
        print("\n=== DIAGNOSTIC TROUBLE CODES ===")
        if not codes:
            print("No confirmed Mode 03 codes returned (or this adapter/vehicle did not provide a decodable response).")
            print(f"Adapter response: {raw}")
        for code in codes:
            print(f"\n{code}")
            records = lookup_code(code, make=args.make, model=args.model, year=args.year, engine=args.engine, market="IN")
            external = lookup_external_code(code, args.make) if not records else None
            if records:
                for record in records:
                    print(f"Meaning: {record['description']}")
                    print(f"System: {record.get('system', 'Not specified')}")
                    print(f"Verification: {record.get('verification_status', 'community_review_required')}")
                    scope = record.get("vehicle_scope", {})
                    makes = scope.get("make", ["*"])
                    models = scope.get("model", ["*"])
                    print(f"Vehicle scope: {', '.join(makes)} / {', '.join(models)}")
                    for cause in record.get("causes", []):
                        print(f"Possible cause: {cause}")
                    for symptom in record.get("symptoms", []):
                        print(f"Possible symptom: {symptom}")
                    for check in record.get("checks", []):
                        print(f"Check: {check}")
                    for repair in record.get("repair_guidance", []):
                        print(f"Repair guidance: {repair}")
                    for source in record.get("source", []):
                        if isinstance(source, dict):
                            print(f"Source: {source.get('title', 'Reference')} {source.get('url', '')}")
            elif external:
                print("Meaning:", external.get("description", "Description unavailable"))
                print("Database manufacturer:", external.get("manufacturer") or "Generic")
                print("Database source: Wal33D/dtc-database (MIT; external dataset)")
                print("Applicability: code definition only; exact model/year and repair procedure not verified")
            elif code in DTC_DESCRIPTIONS:
                title, fix = DTC_DESCRIPTIONS[code]
                print(f"Meaning: {title}")
                print(f"Suggested checks: {fix}")
            else:
                print("Meaning: Not in the India DTC database. Do not guess; contribute a verified record.")
        if args.clear:
            print("\nWARNING: Mode 04 may erase diagnostic evidence and reset readiness monitors.")
            if input("Type CLEAR to confirm: ").strip() == "CLEAR":
                print("Clear request:", clear_dtcs(scanner))
            else:
                print("Clear request cancelled.")
        print("\nNote: A DTC identifies a detected condition, not automatically a failed part. Verify with service information and measurements.")
        return 0
    except KeyboardInterrupt:
        print("\nScan cancelled.")
        return 130
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    finally:
        if scanner:
            scanner.close()

if __name__ == "__main__":
    raise SystemExit(main())
