# Bluetooth OBD Error Scanner

A cross-platform OBD-II diagnostic project for compatible Bluetooth ELM327-style adapters. The intended workflow is to connect first, identify the adapter/protocol, read supported vehicle data and DTCs, then show code explanations and diagnostic checks.

## Full product requirements

The complete requested target scope (diagnostics, freeze frame, live dashboard, trip analytics, advanced modules, Android, offline/local data and validation gates) is documented in [`docs/FULL_PRODUCT_SPEC.md`](docs/FULL_PRODUCT_SPEC.md). This is a target specification; the implementation status and hardware limitations below remain authoritative. Features are not considered complete until code, tests and supported hardware behavior are verified.

## India vehicle manufacturer and model catalogue

- Catalogue file: `data/vehicle_catalog.json`
- Catalogue browser: `vehicle_catalog.py`
- Categories currently seeded: two-wheelers, passenger cars, three-wheelers, commercial vehicles and tractors.
- Example: Bajaj → Pulsar 150 / Pulsar NS200 / Platina 100.

The catalogue is a starter index, not a complete or year-by-year official Indian registration database. Model names are seeded from manufacturer product pages where available. Historical models, variants, regional versions and discontinued vehicles still need to be added and checked. The catalogue does not imply that every listed vehicle supports generic ELM327.

List manufacturers and models:

```bash
python vehicle_catalog.py
python vehicle_catalog.py --category two_wheeler
python vehicle_catalog.py --category two_wheeler --make Bajaj
```

The scanner can also list them:

```bash
python obd_scanner.py --list-makes --category two_wheeler
python obd_scanner.py --list-models Bajaj --category two_wheeler
```

Select a vehicle when scanning:

```bash
python obd_scanner.py --make Bajaj --model "Pulsar NS200" --year 2024
python ble_obd_scanner.py --make Bajaj --model "Pulsar NS200" --year 2024
```

Vehicle selection is used to filter records that explicitly match the supplied make/model/year/engine. It does not identify a vehicle from a model name alone and does not manufacture missing manufacturer-specific codes.

### India OBD applicability

MoRTH's AIS-137 and Gazette notifications describe OBD requirements by vehicle category and implementation date. The Gazette's two-wheeler provisions distinguish OBD stages and monitoring items; this does **not** mean every two-wheeler can be scanned using any generic ELM327 dongle. Protocol, connector, ECU access and manufacturer-specific diagnostic support must be confirmed for each model/year/variant.

References:
- [MoRTH AIS-137](https://morth.gov.in/sites/default/files/ASI/AUTOMOTIVE%20_INDUSTRY_STANDARD.pdf)
- [Gazette of India 2024](https://egazette.gov.in/WriteReadData/2024/251208.pdf)
- [Bajaj official model range](https://www.bajajauto.com/bikes)
- [Hero MotoCorp official motorcycles](https://m.heromotocorp.com/en-in/motorcycles.html)
- [Honda 2Wheelers India](https://www.honda2wheelersindia.com/)
- [TVS official vehicle range](https://www.tvsmotor.com/our-products/vehicles)

## India vehicle DTC database

The project now includes an extensible JSON database structure intended for Indian-market vehicles and community contributions.

- Built-in starter file: `data/dtc_database.json`
- Database loader and vehicle-scope matching: `dtc_database.py`
- Community contribution folder: `community_db/`
- Contribution template: `contribution_template.json`
- Pack validator: `tools/validate_dtc_pack.py`

The database format supports market, manufacturer, model, year, engine, fuel type, ECU/system, description, possible causes, symptoms, diagnostic checks, repair guidance, verification status and source references. Generic records and vehicle-specific records are kept distinguishable. Exact vehicle-specific records can be added without changing scanner code.

### Add your own vehicle error codes

1. Copy `contribution_template.json` and rename the copy, for example `tata_model_dtc.json`.
2. Replace the example fields with verified information: actual DTC, make, model, model year, engine/fuel, ECU/module, meaning, causes, symptoms, checks, repair steps and source.
3. Validate the JSON file:

```bash
python tools/validate_dtc_pack.py tata_model_dtc.json
```

4. If valid, place the JSON file inside `community_db/`.
5. Submit a GitHub Pull Request so the contribution can be reviewed and merged.

The scanner loads JSON files from `community_db/` automatically. Contributors can add new packs without editing the Python scanner itself.

**Data coverage warning:** The current built-in database is only a small generic OBD-II starter set. It is NOT a complete list of every Indian car, motorcycle, scooter, commercial vehicle, EV, ECU or manufacturer-specific fault code. Many motorcycles and some vehicles do not expose standard OBD-II DTCs through a generic ELM327 adapter. Manufacturer-specific codes require reliable service documentation or validated diagnostic evidence. Unknown or unverified codes must never be presented as confirmed repair instructions.

## Reusable OBD core (initial foundation)

A new `obd_core/` package is being introduced so frontends can share protocol logic:

- `obd_core/transport.py`: byte-oriented transport contract and transport exceptions.
- `obd_core/testing.py`: deterministic MockTransport and JSON command/reply ReplayTransport for tests and demo sessions.
- `tests/fixtures/elm_basic_session.json`: first golden ELM command/reply fixture.
- `tests/test_obd_core_testing.py`: mock/replay transport tests.
- `obd_core/elm327.py`: serialized ELM command engine, initialization sequence, response status classification, adapter/protocol identification.
- `obd_core/models.py`: frontend-independent typed diagnostic models.
- `obd_core/modes.py`: initial standard DTC service helpers and supported-PID bitmap reader.
- `tests/test_obd_core.py`: fake-transport unit tests for the initial core layer.

**Migration status:** this is the first reusable-core foundation. The existing SPP/BLE CLI scripts have not yet been fully migrated to use it; their existing code paths remain in place. The current core transport contract is synchronous and must be adapted by platform-specific SPP/BLE transport implementations. ISO-TP reassembly, comprehensive adapter compatibility, robust multi-ECU handling and physical hardware validation are still outstanding.

Run the core tests with:

```bash
python -m unittest discover -s tests -v
```

## Current scanner implementation

### Bluetooth Classic SPP
- `obd_scanner.py` communicates with an ELM327-compatible adapter exposed as a serial port.
- Automatically probes visible serial ports when `--port` is omitted.
- Reads adapter identification and protocol information.
- Requests stored Mode 03 DTCs and attempts VIN retrieval through Mode 09 PID 02.
- Uses the extensible India DTC database for explanations.

### Bluetooth Low Energy (BLE GATT)
- `ble_obd_scanner.py` scans nearby BLE devices and lets the user select one, or accepts a device address/name.
- Connects over GATT and looks for a usable write/notify characteristic pair.
- Recognizes the Nordic UART UUID pair only when those exact characteristics are present.
- Other GATT layouts require the adapter's actual write and notify UUIDs.

BLE adapters do not all use the same GATT UUIDs or ELM command protocol. Compatibility with every adapter is not guaranteed.

## Expanded DTC definitions (automatic first-run download)

The scanner now has an optional broad DTC definition source from
[Wal33D/dtc-database](https://github.com/Wal33D/dtc-database), licensed under MIT.
Its upstream README reports a dataset snapshot of 18,805 definition rows, 12,128
unique codes, 9,415 generic definitions and 9,390 manufacturer-specific definitions
across 33 manufacturers. Counts may change as upstream updates the dataset.

On the first code lookup, `external_dtc_database.py` downloads the upstream
SQLite database from its public raw GitHub file and validates that it contains
the expected table and a substantial record count. It caches the file at
`data/external/dtc_codes.db`; subsequent lookups use the local cache. An internet
connection is required for the initial download. If download fails, the scanner
falls back to the project's bundled JSON starter database and its built-in descriptions.

Important: this is a much broader **code-definition** database, not a complete
all-vehicle service database. Manufacturer labels are not exact model/year/engine
compatibility. It does not supply verified repair procedures for every code and
does not guarantee coverage of all Indian bikes, scooters, tractors, commercial
vehicles or every ABS/SRS/ECU module. The scanner prints a caution for external
results. Codes not found are never guessed. The upstream dataset and its license
are credited in `THIRD_PARTY_DTC_DATABASE_LICENSE.txt`.

## Requirements and installation

- Python 3.10+
- Compatible vehicle diagnostic interface
- ELM327-compatible Bluetooth adapter
- SPP: OS-paired adapter exposed as a serial port
- BLE: adapter exposing ELM-style commands over GATT write/notify

```bash
python -m pip install -r requirements.txt
```

## Run tests

```bash
python -m unittest discover -s tests -v
```

## Run: Bluetooth Classic SPP

Optional vehicle filters (use the exact manufacturer/model spelling from the catalogue):
```bash
python obd_scanner.py --list-makes --category two_wheeler
python obd_scanner.py --list-models Bajaj --category two_wheeler
python obd_scanner.py --make Bajaj --model "Pulsar NS200" --year 2024
```


```bash
python obd_scanner.py --list-ports
python obd_scanner.py
```

Specify a port when needed:

Windows: `python obd_scanner.py --port COM5`

Linux: `python obd_scanner.py --port /dev/rfcomm0`

## Run: Bluetooth Low Energy (BLE)

Optional vehicle filters:
```bash
python ble_obd_scanner.py --list-makes --category two_wheeler
python ble_obd_scanner.py --list-models Bajaj --category two_wheeler
python ble_obd_scanner.py --make Bajaj --model "Pulsar NS200" --year 2024
```


```bash
python ble_obd_scanner.py
```

Known device:

```bash
python ble_obd_scanner.py --address "DEVICE_ADDRESS"
```

If needed, provide actual GATT UUIDs:

```bash
python ble_obd_scanner.py --address "DEVICE_ADDRESS" --write-uuid "WRITE_UUID" --notify-uuid "NOTIFY_UUID"
```

## Platform notes

| Platform | SPP | BLE |
|---|---|---|
| Windows | When paired adapter exposes COM port | Supported by Bleak where Windows Bluetooth stack allows |
| Linux | When bound as RFCOMM serial device | Supported by Bleak with BlueZ and permissions |
| Android / Termux | Only if Android exposes accessible RFCOMM serial device | Not guaranteed; native Android BLE support is still planned |

Native Android pairing, permissions and BLE app integration are not implemented yet.

## Diagnostic limitations

- SPP and BLE scanners now request stored Mode 03, pending Mode 07 and permanent Mode 0A powertrain DTCs; they also query a limited set of supported standard Mode 01 live PIDs and common Mode 02 freeze-frame PIDs (frame 0).
- `--clear` sends Mode 04 only after the user types `CLEAR`; it may erase diagnostic evidence and reset readiness monitors. ECU/adapter confirmation varies and physical validation is pending.
- Live PID support is currently a starter subset, not a 40+ PID interactive dashboard. Freeze-frame support currently reads a limited common PID set from frame 0; complete multi-frame/frame-selection handling is not implemented. Readiness/emissions screens, trip recording, performance calculations, CSV export, service reminders, demo mode and native Android UI are not implemented yet.
- Manufacturer-specific PID libraries, ABS/SRS/TCM/BCM module scans and active tests are not implemented; these require validated vehicle-specific protocols and adapter capabilities.
- VIN is attempted; vehicle details are not guessed when unavailable.
- The database validator checks JSON structure, not technical truth. Every submitted record still needs source and human review.
- The vehicle catalogue is a starter index and is not exhaustive. No manufacturer-specific DTC meanings are added without reliable vehicle-specific evidence.
- Model selection filters matching database records; it cannot establish ECU compatibility or identify a model from VIN automatically yet.
- A DTC indicates a detected condition; it does not prove a particular component has failed.
- No physical vehicle/adapter testing is claimed yet.

## License

Apache License 2.0. Copyright 2026 Live Media 48.
