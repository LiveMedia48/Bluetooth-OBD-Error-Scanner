# Bluetooth OBD Error Scanner

A cross-platform OBD-II diagnostic project for compatible Bluetooth ELM327-style adapters. The goal is to connect to the adapter first, read supported vehicle identification data and diagnostic trouble codes (DTCs), then explain each code and verified troubleshooting steps.

## Current development status

**Phase 1 – Python OBD-II core (starter):**
- Communicates with an ELM327-compatible adapter exposed as a serial port by the operating system.
- Initializes the adapter and requests Mode 03 stored trouble codes.
- Attempts to read the VIN using Mode 09 PID 02.
- Shows verified starter explanations for a small set of common DTCs.
- Unknown codes are shown without inventing a meaning.\n\n**Phase 2 – Bluetooth serial auto-detection (starter):**\n- When no `--port` is supplied, the program checks OS-visible serial ports for an ELM327-compatible adapter.\n- Reads adapter identification (`ATI`, `AT@1`) and selected OBD protocol (`ATDP`, `ATDPN`).\n- If no adapter responds, it stops and asks the user to pair/connect the adapter and expose its serial port.

This is an initial working core, not yet the complete cross-platform Bluetooth application.

## Supported connection approach

The Bluetooth adapter must be paired and exposed as a serial connection first:

| Environment | Typical serial port |
|---|---|
| Windows | `COMx` |
| Linux | `/dev/rfcomm0` |
| Termux / Android | Only if the Android device and Termux setup expose an RFCOMM serial device to the process |

Bluetooth Classic SPP and Bluetooth Low Energy (BLE) are different transports. This first core targets serial/SPP adapters. BLE support and native Android Bluetooth pairing are planned as separate platform modules. Termux does not provide universal Bluetooth RFCOMM access on every Android device; compatibility must be verified on the actual phone and adapter.

## Requirements

- Python 3.10+
- A compatible OBD-II vehicle
- A Bluetooth OBD-II adapter that supports ELM327-style commands over Bluetooth Classic SPP
- Bluetooth paired in the operating system and a serial port assigned

## Install

```bash
python -m pip install -r requirements.txt
```

## Find the serial port

```bash
python obd_scanner.py --list-ports
```

## Run a scan

Windows example:

```bash
python obd_scanner.py --port COM5
```

Linux example:

```bash
python obd_scanner.py --port /dev/rfcomm0
```

Use the actual port shown on your system. The baud rate defaults to 38400; some adapters require another rate:

```bash
python obd_scanner.py --port /dev/rfcomm0 --baud 9600
```

## Important diagnostic notes

- A Bluetooth connection alone does not guarantee that an adapter supports all OBD-II commands.
- VIN and vehicle details are displayed only when the vehicle/ECU supplies them. Exact make/model/engine identification may require manufacturer-specific data and cannot be guaranteed from every adapter.
- OBD-II DTCs identify detected conditions; they do not prove that a particular component has failed. Follow the checks shown and confirm with measurements/service information.
- This version reads stored Mode 03 codes only. Pending/permanent codes, live sensor data, freeze-frame data, manufacturer-specific modules, and code clearing are not implemented yet.
- Do not clear codes as a substitute for diagnosing the cause. Code clearing will be added only with an explicit confirmation step.

## Roadmap

1. Native Bluetooth discovery/pairing and BLE transport support (not yet implemented by this serial/SPP phase).
2. Cross-platform transport layer: Windows, Linux and Android/Termux-specific support.
3. More OBD services: pending/permanent DTCs, freeze-frame and live PIDs.
4. Vehicle identification using VIN and ECU responses, with clear confidence/unknown states.
5. A verified DTC knowledge base with causes, symptoms, checks and repair guidance.
6. Scan history and exportable diagnostic reports.

## License

Apache License 2.0. Copyright 2026 Live Media 48.
