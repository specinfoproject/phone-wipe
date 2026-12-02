# 📋 Changelog — SpecInfo PhoneWipe

All notable changes, new hardware integrations, and bug fixes in **SpecInfo PhoneWipe** are documented in this file.  
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and [Semantic Versioning](https://semver.org/).

---

## [Unreleased] — Planned for Future Releases
- **1-Click Windows `libimobiledevice` Downloader:** Automated helper for fetching signed iOS/iPadOS USB utilities on Windows without manual `PATH` setup.
- **Local `.ipsw` Firmware Cache (`./cache/ipsw/`):** Download signed iOS/iPadOS restore images once (`7–9 GB`) and reuse across multi-device batches offline.
- **Additional Zebra Label Sizes:** Built-in presets for `57 × 32 mm` and `100 × 50 mm` box labels alongside the standard `50 × 25 mm` back-cover sticker.
- **Samsung Open-Source Heimdall Integration:** Optional Odin/Download mode flashing status helper.

---

## [1.1.0] — 2026-12-02
### Added
- **Batch / Lot Tagging & Filtered CSV Exporter:** Added inline **`📦 Batch`** tagger (`active_batch_id`, e.g., `PALETA-04`) and an interactive **Export Audit Batch CSV** modal supporting **Today Only**, **Selected Batch / Lot ID**, **Current Session**, **Custom Date Range**, and **Unlimited History** (no 200-row cap), plus one-click filters to exclude `Demo Lab` test records or `BLOCKED_LOCKED` refusals.
- **ISO/IEC 18004 Scannable QR Code SVG Engine (`core/qr_svg.py`):** Pure-Python Reed-Solomon GF(256) QR encoder (zero `pip` dependencies) with automatic 8-mask penalty selection, 4-module white quiet zone, and 1:1 proportional `400 × 200` vector `<svg>` sticker layout for instant smartphone camera scanning on screen, browser `50 × 25 mm` printouts, A4 audit certificates, and raw Zebra ZPL (`^BQN,2,3^FDMA`).
- **Built-in Update Checker (`core/updater.py`):** Top-bar **`v1.1.0 • Check Updates`** button querying GitHub Releases (`specinfoproject/phone-wipe`) on demand, optional startup check opt-in, release notes viewer, and built-in `CHANGELOG.md` viewer.
- **1-Click Official Google ADB & Fastboot Updater:** Downloads fresh `platform-tools` directly from `dl.google.com` inside the Updates modal (automatically runs `adb kill-server` first on Windows to unlock `adb.exe`).
- **Windows 10/11 Zero-Install Portable Package (`SpecInfo-PhoneWipe-Windows-Portable-v1.1.zip`):** Native windowless Go GUI launcher (`SpecInfo-PhoneWipe.exe`), bundled official Python 3.12.8 Embeddable (`runtime/`), bundled `adb.exe` & `fastboot.exe`, frameless `--app` window mode, single-instance guard, and **`⏻ Quit`** button (`POST /api/shutdown`).
- **Raw USB `VID:PID` Offline & Boot-Mode Detector (`core/usb_detector.py`):** Detects powered-off charging devices, PIN-locked screens, **iOS/iPadOS Recovery (`05ac:1281`)**, **DFU (`05ac:1227`)**, **Android Fastboot (`18d1:4ee0`)**, and **Samsung Download (`04e8:685d`)** with step-by-step hardware button guidance and Windows `MI_xx` composite deduplication.
- **Full Tablet & iPadOS Support:** Added marketing model dictionary for **iPad, iPad Air, iPad mini, and iPad Pro** (`core/ios_engine.py`), Lenovo Tab (`17ef`) & Amazon Fire (`1949`) USB vendor IDs, and automatic `IMEI` → `SN` fallback on `50 × 25 mm` Zebra stickers for Wi-Fi-only tablets.
- **Service Reboot Shortcuts:** Added `↻ Recovery` and `↻ Fastboot` ADB buttons on authorised Android cards + interactive `PORT 05` USB-state simulator in Demo Lab.
- **Complete Bilingual Documentation (`docs/`):** Added Polish (`INSTALACJA_I_OBSLUGA_PL.md`), English (`WINDOWS_AND_ZEBRA_SETUP_EN.md`), and API/Architecture (`ARCHITECTURE_AND_API.md`) manuals.

### Fixed
- Eliminated background console popup flashes on Windows by passing `CREATE_NO_WINDOW` to all `adb`, `fastboot`, `ideviceinfo`, and `powershell` subprocess calls.
- Fixed `pythonw.exe` `None` `stdout`/`stderr` stream handling by routing background logs cleanly to `data/server.log`.
- Ensured deterministic SQLite connection cleanup via `contextlib.closing` (`core/db.py`).

---

## [1.0.0] — 2026-12-01
### Added
- Initial **MIT Open-Source** release of the local offline USB-C Phone & Tablet Workbench (`http://127.0.0.1:8765`, pure Python 3 standard library, zero `pip` dependencies).
- Multi-port Android (`adb` / `fastboot`) & iOS (`libimobiledevice` / `idevicerestore`) discovery, battery health/cycle telemetry, encryption check, and strict **White-Hat Legal Lock Guardrail** (`HTTP 403` refusal when Find My, Google FRP, or MDM is active — zero bypasses).
- Native **Zebra `50 × 25 mm` (`5 × 2.5 cm`) ZPL Engine** (`203 DPI` & `300 DPI`) with Windows `winspool.drv` RAW spooler (`ctypes`), TCP port `9100`, Linux USB/CUPS, scannable **Code 128 SVG** preview, and `Auto-Print on Verified Wipe`.
- Tamper-evident **SHA-256** SQLite audit log (`data/audit.db`), printable **A4 Audit Report (HTML/PDF)**, and **Batch CSV** export.
