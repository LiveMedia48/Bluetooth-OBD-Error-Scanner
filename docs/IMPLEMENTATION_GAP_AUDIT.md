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


## Supplied gap-list status — item-by-item

This section maps each item from the project owner's checklist to the repository state. "Partial" means code exists but coverage and validation are incomplete.

| Checklist item | Current status | Evidence / remaining work |
|---|---|---|
| Only stored Mode 03 DTCs | **Corrected / partial** | Mode 03 exists; Mode 07 and Mode 0A helpers also exist in SPP and BLE service modules. |
| Pending / permanent DTC | **Partial** | Mode 07 and 0A request/decoding paths exist. Verify ECU support, negative responses and multi-ECU behavior. |
| Freeze-frame data | **Partial** | Mode 02 common PID reads for frame 0 exist. Frame enumeration, multiple-frame selection and robust validation remain. |
| Live PID data | **Partial** | Mode 01 bitmap discovery and a limited PID formula set exist. No continuous dashboard or broad validated PID registry. |
| Manufacturer-specific module scan | **Missing** | No complete ABS/SRS/TCM/BCM or manufacturer diagnostic protocol implementation. |
| Clear DTC | **Partial** | Mode 04 request and CLI confirmation exist. ECU acknowledgement and monitor-reset behavior vary; this is not a guaranteed clear operation. |
| VIN / vehicle information | **Partial / unverified** | Mode 09 PID 02 VIN attempt exists. If ECU/adapter does not return a valid VIN, automatic vehicle identification is unavailable. |
| Small generic built-in DTC database | **Known limitation** | Bundled JSON is a starter set; external source broadens definitions but does not provide verified repair instructions for every vehicle. |
| Generic ELM327 and two-wheelers | **Unverified** | Compatibility is model/year/variant/ECU/connector/protocol specific. Do not claim all bikes work. |
| Incomplete vehicle catalogue | **Known limitation** | Starter catalogue only; historical models, variants and year coverage need expansion and source review. |
| Model selection does not prove ECU compatibility | **Known limitation** | Selection filters database records; it is not a live ECU handshake or compatibility certification. VIN decoding and verified protocol profiles remain. |
| External DTC database needs first internet download | **Current behavior** | First lookup downloads the optional upstream database; local cache supports later offline lookup. Bundled fallback is available if download fails. |
| External DTC model/year accuracy | **Known limitation** | Manufacturer/code labels do not prove exact model/year/engine fitment. |
| Verified repair instructions absent | **Known limitation** | Generic diagnostic checks may exist, but source-verified vehicle-specific repair procedures are not complete. |
| BLE UUID compatibility | **Partial** | BLE GATT discovery and a Nordic UART profile are supported; ambiguous layouts require explicit UUIDs. |
| Native Android BLE / Termux | **Missing / platform-limited** | Python BLE CLI is not a native Android application. Termux BLE/SPP behavior depends on Android permissions and device support. Native Kotlin BluetoothSocket and BLE GATT app is still required for reliable Android support. |
| Real vehicle / adapter testing | **Not verified** | No physical hardware test evidence is recorded. |
| Community validator checks only JSON structure | **Known limitation** | Schema validation cannot prove a DTC meaning, source, vehicle applicability or repair procedure is technically correct. Review and evidence workflow is still needed. |
| Trip analytics and live dashboard | **Not implemented** | Requirements exist, but no completed trip recorder, persistent analytics pipeline or interactive dashboard is delivered. |

### Implementation order from this checklist

1. **Stabilize the core:** fix and test ELM response parsing, transport timeouts, initialization, DTC decoding and supported PID bitmap handling; migrate SPP and BLE frontends to `obd_core`.
2. **Close standard OBD gaps:** strengthen Mode 01/02/03/04/07/0A, add PID registry metadata, response validation, freeze-frame handling and tests.
3. **Add transport reliability:** SPP and BLE adapters, UUID presets, session replay, ISO-TP and multi-ECU response handling.
4. **Build native Android:** Kotlin SPP/BLE, permissions, connection UI and lifecycle-safe foreground trip recording.
5. **Build data quality and user features:** VIN/profile confidence, sourced DTC packs, catalogue coverage, dashboard, trip analytics and maintenance logs.
6. **Validate before claiming support:** CI tests plus documented hardware tests for each exact adapter + vehicle + year + variant + ECU combination.

**Release gate:** No universal compatibility claim, no guaranteed repair instruction, and no "hardware tested" claim until the corresponding evidence is recorded.


## Updated owner checklist — 2026-12-01

The latest checklist supersedes earlier wording where it is more precise. Current state is assessed against checked-in Python code, not planned features.

| Updated requirement | Status | Remaining acceptance work |
|---|---|---|
| Mode 01 40+ PID dashboard | **Partial / missing UI** | Existing small PID starter registry; expand validated definitions and build continuous dashboard. |
| Mode 02 multi-frame selection | **Partial** | Frame 0 only; discover available frames, allow selection and validate response frame IDs. |
| Mode 05 / 06 / 09 Cal ID, CVN, ECU name | **Missing / partial** | VIN Mode 09 PID 02 attempt exists; implement supported Mode 05/06 tests and Mode 09 PID 04/06 with ECU identity handling where specified. |
| PID bitmaps 00/20/40/60 | **Partial** | Current supported live scan reads only 00/20/40; add 60 and continuation-bit logic. |
| Manufacturer PID packs and ABS/SRS/TCM/BCM | **Missing** | Define sourced, vehicle-scoped PID packs separately from standard OBD; module scan requires manufacturer-specific addressing/protocol data. |
| Active tests | **Missing** | Require exact vehicle support, explicit safety interlock and validated command definitions; not a generic safe OBD feature. |
| Readiness / emissions screen | **Missing** | Implement Mode 01 PID 01/41 status parsing, readiness monitor bits and clear-after-reset caveats. |
| Trip recording / graphs / CSV | **Missing** | Poll scheduler, timestamped persistence, graph UI and CSV export absent. |
| Eco score / fuel / service reminders | **Missing** | Fuel/economy estimates need validated inputs and estimate labels; maintenance log/reminder module absent. |
| Demo mode | **Missing** | Add deterministic recorded-session demo, clearly labelled simulated and isolated from real vehicle commands. |
| SPP/BLE migration to obd_core | **Not migrated** | Existing scripts still use legacy service helpers; migrate behind compatibility tests before deleting old paths. |
| ISO-TP multi-frame CAN | **Missing** | No robust ISO-TP segmentation/reassembly, flow-control or CAN addressing layer. |
| User-visible protocol auto-detection | **Partial** | ATSP0 and ATDPN/ATDP queries exist; protocol result and detection state need consistent CLI/UI exposure. |
| Robust adapter response parsing | **Partial** | Some status strings are handled; normalize line endings, headers, CAN frames, negative responses, BUFFER FULL and malformed/truncated payloads. |
| Adapter compatibility matrix | **Missing** | Add evidence-based matrix for ELM327 clones, STN1110 and OBDLink families; distinguish protocol support from tested adapter firmware. |
| BLE adapter presets and discovery | **Partial / missing presets** | Characteristic auto-discovery exists; HM-10, JDY-08, Vgate and OBDLink CX verified profiles/presets absent. |
| Native Android pairing / BLE / SPP / permissions / APK | **Missing** | Python BLE script is not native Android support; Kotlin Bluetooth APIs, runtime permissions, lifecycle and signed APK build absent. |
| PyInstaller builds | **Missing** | No reproducible Windows/macOS/Linux desktop packaging pipeline recorded. |
| GUI screens and wizard | **Missing** | Current frontend is CLI; no connection wizard, dashboard, DTC, trip or vehicle-profile GUI. |
| Two-wheeler compatibility | **Unverified** | Test exact model/year/variant/connector/ECU/adapter combinations; generic ELM label is insufficient. |
| DTC DB schema / priority / merge / confidence | **Partial / missing** | Existing records and sources exist, but versioned schema, deterministic precedence, confidence semantics and migration are incomplete. |
| Community dedupe / source reachability | **Partial / missing** | Current validator checks structure; duplicate detection, source URL validation and technical review workflow absent. |
| Signed DB packs | **Missing** | No cryptographic signing, trusted-key management or signature verification. |
| MIT / Apache NOTICE distribution | **Needs audit** | Verify bundled upstream license texts and NOTICE obligations before packaging/release. |
| pyproject / Ruff / mypy CI | **Missing** | No complete standardized Python build, lint, type-check and CI gate. |
| Hardware smoke-test script | **Missing** | Add safe read-only tool with adapter, protocol, VIN, supported PID and DTC checks; destructive Mode 04 must not run automatically. |
| MockTransport / golden fixtures / property tests | **Partial** | Basic fake transport tests exist; reusable MockTransport, replay fixtures, property-based coverage and protocol golden sessions are still needed. |
| Physical hardware acceptance | **Blocked / unverified** | No real vehicle + adapter test evidence is recorded. |
| Privacy / accessibility / i18n | **Missing** | Local-first data policy, export/delete controls, accessible UI and Malayalam/Hindi/English localization absent. |
| VIN-based vehicle identification | **Partial / missing** | VIN request attempt exists; robust multi-frame VIN extraction, decoding and confidence-scored matching absent. |
| Unsupported vehicle / troubleshooting UX | **Missing** | Need clear unsupported/not-tested/adapter-incompatible states and guided troubleshooting. |

### Updated implementation sequence

**Phase A — engineering reliability (do first):**
1. Add MockTransport and golden ELM response fixtures.
2. Complete core parsing, PID bitmap continuation (00/20/40/60), protocol reporting and test coverage.
3. Migrate SPP and BLE service logic to the shared core without breaking existing CLI behavior.
4. Add ISO-TP reassembly and multi-frame VIN/Mode 09 parsing.

**Phase B — standard OBD coverage:**
5. Add Mode 05, 06, 09 metadata, readiness monitor parsing and multi-frame freeze-frame handling.
6. Expand the PID registry from verified SAE definitions; keep unsupported/failed/unavailable distinct.
7. Add safe demo/replay mode and read-only hardware smoke testing.

**Phase C — user-facing product:**
8. Build desktop GUI and dashboard, then trip recording, graphs, CSV and maintenance features.
9. Build native Android Kotlin SPP/BLE and package APK.
10. Add adapter presets/matrix and vehicle-profile evidence.

**Phase D — data quality and release:**
11. Version and validate DTC packs, deterministic merge, duplicate detection, source checks and signed packs.
12. Add pyproject, Ruff, mypy, CI, PyInstaller workflows and license/NOTICE audit.
13. Add privacy, accessibility, Malayalam/Hindi/English localization and troubleshooting.
14. Complete physical hardware acceptance matrix before advertising support.

**Priority decision:** Do not begin active tests or manufacturer module control until read-only transport, ISO-TP, vehicle-specific addressing and hardware safety validation are complete.
