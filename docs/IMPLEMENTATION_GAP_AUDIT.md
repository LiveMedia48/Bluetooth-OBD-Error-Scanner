# Implementation Gap Audit — Bluetooth OBD Error Scanner

This audit consolidates the requested gap list against the current repository state. It is a roadmap, not a claim that the listed features are implemented or hardware-verified.

## Status definitions
- **Partial**: a limited implementation exists; not production-complete.
- **Missing**: no complete implementation exists.
- **Unverified**: code or catalogue entry exists, but hardware/vehicle compatibility has not been demonstrated.

## Corrections to the supplied gap list
The statement "only Mode 03 implemented" is outdated. Current Python SPP and BLE flows include:
- Mode 03 stored DTCs.
- Mode 07 pending DTCs and Mode 0A permanent DTCs.
- Mode 01 supported-PID bitmap discovery and a limited set of decoded live PIDs.
- Mode 02 common freeze-frame PIDs for frame 0.
- Mode 04 clear request with typed CLI confirmation.

These are **partial CLI integrations**, not a complete OBD core, GUI, dashboard, or Android app. Mode 05/06/09 full data, 40+ PID registry, multi-frame ISO-TP, full protocol handling, and complete frame selection/history remain gaps.

## Priority 0 — Architecture and transport foundation
- Create reusable `obd_core/` package: `models`, `transport`, `elm327`, `protocol`, `modes`, `pid_registry`, `dtc`, `vehicle_profiles`.
- Keep CLI files as thin frontends; avoid duplicating SPP/BLE service logic.
- Define a transport contract and MockTransport; support recorded-session replay.
- Implement documented ELM init sequence, retry/backoff, adapter response classification, ATDPN protocol reporting, rate/timeout policy.
- Harden response parsing for SEARCHING, BUS INIT, NO DATA, CAN ERROR, BUFFER FULL, STOPPED, and malformed responses.
- Implement ISO-TP multi-frame receive/reassembly with CAN addressing/header handling and tests.
- BLE discovery: inspect characteristics, support configurable UUIDs and adapter presets; do not assume one UUID pair works for all devices.
- Document SPP platform limits. Android SPP requires native BluetoothSocket implementation; Termux serial access is device/OS dependent.

## Priority 1 — OBD service and data coverage
- Expand and validate PID registry (PID, byte length, formula, unit, valid range, supported service).
- Continue PID bitmap discovery through relevant ranges and expose supported/unsupported/failed distinctly.
- Add Mode 05/06/09 data where supported; implement Mode 02 frame listing/selection and stored freeze-frame data.
- Robust DTC decoding and data-driven DTC source/priority/attribution/confidence.
- Manufacturer-specific PID packs must be source-attributed and vehicle/profile scoped.
- Do not infer DTC severity as authoritative from generic code alone; any severity ranking must be marked heuristic.

## Priority 2 — User interface and Android
- Connection wizard: adapter discovery, pairing guidance, connection, initialization, protocol and compatibility state.
- GUI dashboard with gauges, presets and draggable layout; DTC detail/freeze-frame, trip and vehicle-profile screens.
- Native Android Kotlin app: Android 12+ BLUETOOTH_SCAN/CONNECT, legacy location permission handling where required, BluetoothSocket SPP, native BLE GATT, lifecycle/coroutines.
- Foreground service and notification for trip recording; handle Doze/battery constraints.
- APK packaging and repeatable build workflow.
- Surface unsupported, unverified and adapter-limited states in the UI.

## Priority 3 — DTC data quality and vehicle catalogue
- Add schema_version and migration strategy; validate duplicates, required source, verification status, confidence and vehicle scope.
- Define deterministic merge precedence among bundled, community and external packs; show source attribution.
- CI validation for pack structure and duplicate keys; source URL checks should be non-blocking and rate-limited.
- Consider signed data packs for update integrity; bundle required third-party license texts and Apache-2.0 NOTICE when distribution requires them.
- Expand vehicle catalogue year/variant data and add explicit protocol/connector verification status.
- VIN decoding may suggest vehicle identity but cannot establish ECU support. Model selection alone is not compatibility proof.
- Two-wheeler/scooter OBD compatibility remains **unverified per exact model/year/variant/adapter**.

## Priority 4 — Trip, maintenance and analytics
- Throughput-aware fast/slow PID polling scheduler.
- Async SQLite ring-buffer/log writer and session persistence.
- Trip metrics, graphing, CSV export (Parquet optional), fuel/economy analysis and clearly labelled estimated metrics.
- Maintenance records and date/distance reminders; distance must be sourced from valid vehicle data or explicitly marked estimated.
- Offline DTC lookup and local-first data controls; telemetry opt-in only.

## Priority 5 — Testing, packaging and UX
- Golden response fixtures for adapters/protocols; recorded ELM session replay.
- Unit/property tests for DTC decode, PID formulas, bounds, malformed/negative responses and ISO-TP.
- CI: tests, Ruff lint, type checks, data-pack validation; report actual results, never assume pass.
- Hardware smoke-test checklist/script and documented manual test results for named adapter + vehicle/ECU + year/variant.
- pyproject.toml, Windows/Linux/macOS packaging as feasible, Android APK build.
- Onboarding, adapter-not-found troubleshooting, unsupported-vehicle explanation, privacy controls, accessibility and Malayalam/Hindi/English localization.

## Acceptance and truthful claims
A feature is complete only when implementation, automated tests and applicable hardware validation are recorded. Generic ELM327 does not guarantee access to ABS/SRS/TCM/BCM, active tests, manufacturer PIDs, or every Indian two-wheeler. Active tests require vehicle-specific support and safety confirmation. Never claim universal vehicle compatibility.
