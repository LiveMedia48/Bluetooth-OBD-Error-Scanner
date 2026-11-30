# Bluetooth OBD Error Scanner

A cross-platform OBD-II diagnostic project for compatible Bluetooth ELM327-style adapters. The intended workflow is: connect to the adapter first, identify the adapter/protocol, request supported vehicle data and DTCs, then show verified explanations and diagnostic checks.

## Current implementation

### 1. Bluetooth Classic SPP (Python)
- `obd_scanner.py` communicates with an ELM327-compatible adapter exposed by the OS as a serial port.
- Automatically probes visible serial ports when `--port` is omitted.
- Reads adapter identification and protocol information.
- Requests stored Mode 03 DTCs and attempts VIN retrieval through Mode 09 PID 02.
- Includes a small starter DTC knowledge base. Unknown codes are displayed without fabricated meanings.

### 2. Bluetooth Low Energy (BLE GATT) (Python)
- `ble_obd_scanner.py` scans nearby BLE devices and lets the user select one, or accepts a device address/name.
- Connects over GATT and looks for a usable write/notify characteristic pair.
- Recognizes the standard Nordic UART UUID pair when those exact characteristics are present.
- Supports adapters with other GATT layouts when their write and notify UUIDs are supplied manually.
- Uses the same DTC decoder and starter explanations as the SPP scanner.

**Important:** BLE adapters do not all use the same GATT service/characteristic UUIDs or the same ELM command protocol. The BLE module cannot guarantee compatibility with every adapter. Some adapters are Bluetooth Classic only; some use proprietary BLE protocols.

## Requirements

- Python 3.10+
- A vehicle with a supported OBD-II diagnostic interface
- An ELM327-compatible Bluetooth adapter
- For SPP: Bluetooth paired by the operating system and exposed as a serial port
- For BLE: a BLE adapter that exposes ELM-style commands through a GATT write/notify characteristic pair

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

## Run the automated tests\n\nRun the DTC decoder tests from the repository root:\n\n\`\`\`bash\npython -m unittest discover -s tests -v\n\`\`\`\n\n## Run: Bluetooth Classic SPP

List serial ports:

```bash
python obd_scanner.py --list-ports
```

Automatic serial-port detection:

```bash
python obd_scanner.py
```

Specify the port manually:

Windows:
```bash
python obd_scanner.py --port COM5
```

Linux:
```bash
python obd_scanner.py --port /dev/rfcomm0
```

## Run: Bluetooth Low Energy (BLE)

Scan nearby BLE devices and select the OBD adapter:

```bash
python ble_obd_scanner.py
```

Connect to a known BLE address/name:

```bash
python ble_obd_scanner.py --address "DEVICE_ADDRESS"
```

If automatic GATT characteristic selection is ambiguous, obtain the adapter's GATT profile and provide both UUIDs:

```bash
python ble_obd_scanner.py --address "DEVICE_ADDRESS" --write-uuid "WRITE_CHARACTERISTIC_UUID" --notify-uuid "NOTIFY_CHARACTERISTIC_UUID"
```

Do not guess UUIDs. They must match the adapter's actual GATT profile.

## Platform notes

| Platform | SPP scanner | BLE scanner |
|---|---|---|
| Windows | Supported when the paired adapter exposes a COM port | Supported by Bleak where the Windows Bluetooth stack and adapter permit GATT access |
| Linux | Supported when paired/bound as an RFCOMM serial device | Supported by Bleak with BlueZ and the required permissions |
| Android / Termux | Only when Android exposes an RFCOMM serial device accessible to Termux | Not guaranteed; Android BLE permissions and platform integration vary. A native Android app/bridge is the planned route for reliable phone support |

Termux cannot be promised to support every Bluetooth Classic RFCOMM or BLE adapter. Android's native Bluetooth APIs are needed for dependable pairing, permission handling, and BLE operation across phone models. Native Android support is not yet implemented.

## Diagnostic coverage and limitations

- Current scan reads stored Mode 03 DTCs only.
- VIN retrieval is attempted; VIN/make/model/engine details are shown only when supplied by the vehicle/ECU.
- Pending and permanent DTCs, freeze-frame data, live sensor PIDs, manufacturer-specific modules, and code clearing are not implemented yet.
- The built-in DTC list is a starter subset, not a complete global repair database.
- A DTC identifies a detected condition; it does not prove that a specific component has failed. Follow vehicle-specific service information and confirm with measurements.
- No physical vehicle/adapter test is claimed. Compatibility must be validated with the actual adapter and vehicle.

## Roadmap

1. Native Android Bluetooth discovery/pairing and BLE GATT app.
2. Android-to-Python/shared diagnostic-core integration where practical.
3. Pending/permanent DTCs, freeze-frame and live data.
4. Broader verified generic and manufacturer-specific DTC knowledge base.
5. Vehicle identification using VIN and ECU responses with explicit confidence/unknown states.
6. Scan history and exportable diagnostic reports.

## License

Apache License 2.0. Copyright 2026 Live Media 48.
