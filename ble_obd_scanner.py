#!/usr/bin/env python3
"""BLE GATT transport for ELM327-compatible Bluetooth Low Energy OBD adapters.

BLE GATT UUID layouts vary by adapter. The program auto-selects a unique
write/notify pair when possible; otherwise pass the characteristic UUIDs.
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from typing import Optional

try:
    from bleak import BleakClient, BleakScanner
except ImportError:
    BleakClient = None
    BleakScanner = None

from obd_scanner import DTC_DESCRIPTIONS, clean_hex_response, decode_dtc_bytes
from dtc_database import lookup_code
from external_dtc_database import lookup_external_code
from vehicle_catalog import list_categories, list_makes, list_models, find_vehicle


class BleELM327:
    def __init__(self, client, write_uuid: str, notify_uuid: str):
        self.client = client
        self.write_uuid = write_uuid
        self.notify_uuid = notify_uuid
        self.buffer = bytearray()
        self.event = asyncio.Event()

    @staticmethod
    def choose_characteristics(services, write_uuid: Optional[str], notify_uuid: Optional[str]):
        chars = [c for service in services for c in service.characteristics]
        writable = [c for c in chars if "write" in c.properties or "write-without-response" in c.properties]
        notifiable = [c for c in chars if "notify" in c.properties or "indicate" in c.properties]
        if write_uuid and notify_uuid:
            return write_uuid, notify_uuid
        pairs = [(w.uuid, n.uuid) for w in writable for n in notifiable if w.service_uuid == n.service_uuid]
        if len(pairs) == 1:
            return pairs[0]
        # Common Nordic UART profile, only when its exact UUIDs are present.
        nus_write = "6e400002-b5a3-f393-e0a9-e50e24dcca9e"
        nus_notify = "6e400003-b5a3-f393-e0a9-e50e24dcca9e"
        if any(c.uuid.lower() == nus_write for c in chars) and any(c.uuid.lower() == nus_notify for c in chars):
            return nus_write, nus_notify
        raise RuntimeError(
            "BLE write/notify characteristics are ambiguous. Supply both "
            "--write-uuid and --notify-uuid from the adapter's GATT profile."
        )

    async def start(self):
        await self.client.start_notify(self.notify_uuid, self._on_notify)

    def _on_notify(self, _sender, data: bytearray):
        self.buffer.extend(data)
        if b">" in self.buffer or b"\r" in self.buffer or b"\n" in self.buffer:
            self.event.set()

    async def command(self, command: str, wait: float = 0.35) -> str:
        self.buffer.clear()
        self.event.clear()
        characteristic = self.client.services.get_characteristic(self.write_uuid)
        await self.client.write_gatt_char(
            characteristic, (command + "\r").encode("ascii"),
            response=("write" in characteristic.properties)
        )
        try:
            await asyncio.wait_for(self.event.wait(), timeout=max(wait, 1.0))
        except asyncio.TimeoutError:
            pass
        await asyncio.sleep(0.15)
        return self.buffer.decode("ascii", errors="replace").replace(">", "").strip()

    async def initialize(self):
        for command in ("ATZ", "ATE0", "ATL0", "ATS0", "ATH0", "ATSP0"):
            response = await self.command(command, 1.0)
            if "?" in response:
                raise RuntimeError(f"Adapter rejected {command}: {response}")

    async def identify_adapter(self):
        info = {}
        for key, command in (("adapter", "ATI"), ("description", "AT@1"),
                             ("protocol", "ATDP"), ("protocol_number", "ATDPN")):
            try:
                info[key] = (await self.command(command)).strip() or "Not reported"
            except Exception:
                info[key] = "Not available"
        return info

    async def read_vin(self):
        response = await self.command("0902", 1.5)
        raw = clean_hex_response(response)
        try:
            start = next(i for i in range(len(raw) - 1) if raw[i:i + 2] == b"\x49\x02") + 2
        except StopIteration:
            return None
        vin = bytes(x for x in raw[start:] if 0x20 <= x <= 0x7E).decode("ascii", errors="ignore")
        import re
        vin = re.sub(r"[^A-HJ-NPR-Z0-9]", "", vin)
        return vin[:17] if len(vin) >= 17 else None

    async def read_dtcs(self):
        response = await self.command("03", 1.5)
        if "NODATA" in response.upper():
            return [], response
        raw = clean_hex_response(response)
        try:
            raw = raw[raw.index(0x43) + 1:]
        except ValueError:
            if "UNABLE TO CONNECT" in response.upper() or "CAN ERROR" in response.upper():
                raise RuntimeError(f"Vehicle did not respond to DTC request: {response}")
            return [], response
        return decode_dtc_bytes(raw), response


async def run(args) -> int:
    if BleakScanner is None:
        raise RuntimeError("BLE support needs bleak. Install dependencies: python -m pip install -r requirements.txt")
    if args.address:
        device = args.address
    else:
        print("Searching nearby BLE devices (turn on the OBD adapter first)...")
        found = await BleakScanner.discover(timeout=args.scan_seconds)
        candidates = list(found)
        if not candidates:
            print("No BLE devices found. Check adapter power and Bluetooth permissions.")
            return 2
        for index, dev in enumerate(candidates):
            print(f"[{index}] {dev.name or 'Unnamed BLE device'} | {dev.address}")
        try:
            selected = int(input("Select OBD adapter number: "))
            device = candidates[selected]
        except (ValueError, IndexError):
            raise RuntimeError("Invalid BLE device selection.")

    async with BleakClient(device) as client:
        if not client.is_connected:
            raise RuntimeError("Could not connect to the selected BLE device.")
        services = client.services
        write_uuid, notify_uuid = BleELM327.choose_characteristics(
            services, args.write_uuid, args.notify_uuid
        )
        scanner = BleELM327(client, write_uuid, notify_uuid)
        await scanner.start()
        await scanner.initialize()
        info = await scanner.identify_adapter()
        print("\n=== BLE OBD ADAPTER ===")
        print(f"Device: {device}")
        print(f"Adapter: {info.get('adapter', 'Unknown')}")
        print(f"Description: {info.get('description', 'Unknown')}")
        print(f"Protocol: {info.get('protocol', 'Unknown')} ({info.get('protocol_number', 'Unknown')})")
        print(f"GATT write: {write_uuid}")
        print(f"GATT notify: {notify_uuid}")
        vin = await scanner.read_vin()
        print(f"VIN: {vin or 'Not provided by vehicle/adapter'}")
        codes, raw = await scanner.read_dtcs()
        from ble_obd_services import read_dtc_mode, read_supported_live_data, read_freeze_frame, clear_dtcs
        pending_codes, pending_raw = await read_dtc_mode(scanner, "pending")
        permanent_codes, permanent_raw = await read_dtc_mode(scanner, "permanent")
        print("\n=== PENDING DTCs (MODE 07) ===")
        print(", ".join(pending_codes) if pending_codes else f"No pending codes returned: {pending_raw}")
        print("\n=== PERMANENT DTCs (MODE 0A) ===")
        print(", ".join(permanent_codes) if permanent_codes else f"No permanent codes returned: {permanent_raw}")
        print("\n=== LIVE DATA (SUPPORTED MODE 01 PIDs) ===")
        try:
            live_data = await read_supported_live_data(scanner)
            for pid, (label, value, _raw_response) in live_data.items():
                print(f"{label}: {value if value is not None else 'Unavailable'} (PID 0x{pid:02X})")
            if not live_data:
                print("No supported standard live PIDs were returned.")
        except Exception as exc:
            print(f"Live data unavailable: {exc}")
        print("\n=== FREEZE FRAME (MODE 02, FRAME 0) ===")
        try:
            freeze = await read_freeze_frame(scanner, 0)
            for pid, (label, value, _raw_response) in freeze.items():
                print(f"{label}: {value if value is not None else 'Unavailable'} (PID 0x{pid:02X})")
            if not freeze:
                print("No freeze-frame data was returned for frame 0.")
        except Exception as exc:
            print(f"Freeze-frame data unavailable: {exc}")
        print("\n=== STORED DIAGNOSTIC TROUBLE CODES ===")
        if not codes:
            print("No decodable Mode 03 stored codes returned.")
            print(f"Adapter response: {raw}")
        for code in codes:
            print(f"\n{code}")
            records = lookup_code(code, make=args.make, model=args.model, year=args.year, engine=args.engine, market="IN")
            external = lookup_external_code(code, args.make) if not records else None
            if records:
                for record in records:
                    print("Meaning:", record.get("description"))
                    print("System:", record.get("system", "Not specified"))
                    print("Verification:", record.get("verification_status", "community_review_required"))
                    scope = record.get("vehicle_scope", {})
                    print("Vehicle scope:", scope.get("make", ["*"]), "/", scope.get("model", ["*"]))
                    for item in record.get("causes", []): print("Possible cause:", item)
                    for item in record.get("symptoms", []): print("Possible symptom:", item)
                    for item in record.get("checks", []): print("Check:", item)
                    for item in record.get("repair_guidance", []): print("Repair guidance:", item)
                    for source in record.get("source", []):
                        if isinstance(source, dict): print("Source:", source.get("title", "Reference"), source.get("url", ""))
            elif external:
                print("Meaning:", external.get("description", "Description unavailable"))
                print("Database manufacturer:", external.get("manufacturer") or "Generic")
                print("Database source: Wal33D/dtc-database (MIT; external dataset)")
                print("Applicability: code definition only; exact model/year and repair procedure not verified")
            elif code in DTC_DESCRIPTIONS:
                title, checks = DTC_DESCRIPTIONS[code]
                print(f"Meaning: {title}")
                print(f"Suggested checks: {checks}")
            else:
                print("Meaning: Not in the India DTC database; no unverified description is shown.")
        if args.clear:
            print("\nWARNING: Mode 04 may erase diagnostic evidence and reset readiness monitors.")
            if input("Type CLEAR to confirm: ").strip() == "CLEAR":
                print("Clear request:", await clear_dtcs(scanner))
            else:
                print("Clear request cancelled.")
        print("\nA code indicates a detected condition, not automatic proof of a failed part.")
        return 0


def main():
    parser = argparse.ArgumentParser(description="Scan stored OBD-II codes through a BLE ELM-compatible adapter.")
    parser.add_argument("--address", help="BLE device address/name; omit to scan and select")
    parser.add_argument("--scan-seconds", type=float, default=8.0)
    parser.add_argument("--clear", action="store_true", help="Request Mode 04 clear after scan; requires typing CLEAR")
    parser.add_argument("--write-uuid", help="GATT characteristic UUID used to write ELM commands")
    parser.add_argument("--notify-uuid", help="GATT characteristic UUID used for adapter responses")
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
    if bool(args.write_uuid) != bool(args.notify_uuid):
        parser.error("--write-uuid and --notify-uuid must be supplied together")
    try:
        return asyncio.run(run(args))
    except KeyboardInterrupt:
        print("\nScan cancelled.")
        return 130
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
