# Bluetooth OBD Scanner — Full Product Specification

This document records the required product scope for LiveMedia48/Bluetooth-OBD-Error-Scanner. It is a target specification, not a claim that every feature is implemented.

## 1. Connection and adapter layer
- ELM327-compatible Bluetooth Classic SPP, BLE GATT, and Wi-Fi/TCP adapters.
- Adapter discovery, pairing/connect workflow, configurable BLE write/notify UUIDs, connection state and reconnect handling.
- Initialize each new adapter session with supported ELM commands including ATE0, ATL0, ATS0; detect and report unsupported commands rather than silently assuming success.
- Run I/O asynchronously; never block UI/main thread.
- Windows, Linux, and Android/Termux support where OS adapter access permits. Native Android app is the intended route for reliable Android Bluetooth permissions and BLE support.

## 2. Standard OBD-II diagnostics
- Confirmed/stored Mode 03, pending Mode 07, permanent Mode 0A DTCs.
- Mode 04 clear request with explicit confirmation, clear-result validation, and warning that codes/freeze frame/readiness evidence may be erased.
- Mode 02 freeze-frame records, including frame number and supported RPM, load, coolant temperature, speed, fuel trim and other available PIDs.
- MIL status, readiness monitors, supported service/PID discovery, protocol and VIN where available.
- Explain each DTC with severity 1–5, symptoms, likely causes, checks, next action and repair guidance. Unknown/unverified definitions must be clearly labelled, never guessed.

## 3. Live data and dashboard
- Support dynamic discovery of standard PIDs and a library with at least 40 standard/commonly used PID definitions where the ECU reports them.
- RPM, speed, coolant/intake/ambient temperatures, fuel pressure, O2/lambda readings, short/long fuel trims, load, throttle, MAF, voltage and supported additional parameters.
- Custom dashboard with add/remove/reorder gauges; analog, digital and HUD display modes.
- Label unavailable/unsupported data explicitly; never show fabricated values.

## 4. Performance, trip and economy
- Trip capture: start/stop, distance, duration, average/max speed, sensor logs and CSV export.
- Fuel use/cost calculations only when required fuel-rate/MAF/fuel-type data and user settings are available; identify estimates.
- Acceleration timing from timestamped speed samples. Torque and horsepower are estimates unless verified powertrain/load data and vehicle parameters are available; show assumptions and confidence.
- Eco score with transparent scoring factors and practical economy suggestions.

## 5. Advanced and manufacturer-specific diagnostics
- Emissions/readiness checks, oxygen sensor and catalyst/EVAP monitor data where standard services support them.
- Extensible manufacturer PID and module profiles for Ford, GM, Toyota, BMW and additional makes, with documented sources and vehicle applicability.
- ABS, SRS, TCM, BCM, hybrid/EV battery and other modules only with compatible vehicle-specific protocol, adapter and validated definitions.
- Active tests (fan, injector, etc.) only when the vehicle/module explicitly supports the command. Require clear safety warnings and confirmation; do not issue unsupported commands.

## 6. Local data, service and privacy
- Offline DTC lookup and offline scan/live data.
- Local encrypted or appropriately protected vehicle profiles, diagnostic history, freeze-frame and trip records.
- Multi-vehicle garage, service records, mileage/date reminders and user-configurable maintenance intervals.
- On-device trend analysis (battery voltage, warm-up, recurring DTCs) without cloud dependency.
- Demo mode with simulated data clearly marked as DEMO.

## 7. Android requirements
- Native Android app with Android 12+ BLUETOOTH_CONNECT / BLUETOOTH_SCAN runtime permissions and appropriate legacy-version handling.
- BLE and Classic Bluetooth handling, adapter pairing, connection status and permission denial/revocation flows.
- Kotlin coroutines / Dispatchers.IO for Bluetooth and OBD operations; UI state updates on main dispatcher.
- Termux Python support is best-effort and depends on Android exposing the relevant Bluetooth transport; native app is required for robust system-level pairing and BLE workflows.

## 8. Validation and release gates
- Unit tests for byte framing, DTC decoding, PID bitmaps/scaling, freeze-frame parsing, CSV output, trip calculations, severity mapping and service commands.
- Mock adapter tests for SPP/BLE/Wi-Fi transport state and error handling.
- GitHub Actions test suite must pass before claiming code validation.
- Hardware-in-the-loop test matrix must record adapter model/firmware, vehicle make/model/year/engine, protocol, supported services and observed results.
- README feature status must distinguish implemented, partially supported, planned and hardware-validated features.
- No universal compatibility claim. Vehicle, ECU, adapter and regional OBD requirements vary.
