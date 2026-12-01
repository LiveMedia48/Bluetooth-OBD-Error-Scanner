# Local OBD Web Dashboard

The first web-dashboard milestone adds a local HTML dashboard for Bluetooth Classic SPP adapters exposed by the operating system as serial ports.

## Start

Install the project requirements, pair the Bluetooth Classic adapter in the operating system, and make sure it is exposed as a serial port.

```bash
python -m pip install -r requirements.txt
python web_dashboard.py
```

Open the local URL printed by the program (default: `http://127.0.0.1:8765/`) in the same device's browser. Select the adapter's serial port and press **Connect**.

Optional arguments:

```bash
python web_dashboard.py --port 8765 --baud 38400 --refresh 1.5
```

The server binds to `127.0.0.1` by default and is not exposed to the local network. To intentionally make it reachable from another device on a trusted LAN, pass `--host 0.0.0.0` and use the host computer's LAN IP. Do not expose this unauthenticated development server to the public internet.

## Current implementation boundary

- Implemented in this milestone: local HTTP server, serial-port discovery, SPP connection, ELM initialization, supported Mode 01 live-PID polling, VIN attempt and stored/pending/permanent DTC retrieval.
- Not yet implemented in the web dashboard: BLE GATT connection, Wi-Fi/TCP adapter connection, reconnect workflow, freeze-frame screen, DTC detail/repair guidance, trip recording and native Android app.
- Termux SPP works only if Android/Termux exposes the paired adapter as a serial/RFCOMM device and the required permissions are available. This is not guaranteed on every Android build.
- A successful adapter initialization does not by itself prove that the vehicle ECU responded. The live-data area only displays values returned for supported PIDs.
- No physical vehicle or adapter validation is claimed by this software milestone.
