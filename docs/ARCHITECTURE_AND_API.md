# 🏗️ SpecInfo PhoneWipe — Architecture, Database Schema & Local REST API

## 1. System Architecture

```mermaid
flowchart LR
    subgraph USB["USB-C Bus & Simulators"]
        A["Android ADB / Fastboot\n(core/android_engine.py)"]
        I["iOS libimobiledevice / Recovery\n(core/ios_engine.py)"]
        R["Raw USB VID:PID Scanner\n(core/usb_detector.py)"]
        D["Demo Lab (Ports 01–05)\n(core/demo_engine.py)"]
    end

    S["AppContext & ThreadingHTTPServer\n(app.py • 127.0.0.1:8765)"]
    DB[("SQLite + SHA-256\ndata/audit.db\n(core/db.py)")]
    Z["Zebra 50×25mm ZPL Engine\nwinspool.drv / TCP 9100 / CUPS\n(core/zebra_zpl.py)"]
    REP["A4 Audit HTML & CSV\n(core/reports.py)"]
    UI["Dark OLED Web UI + Code 128 SVG\n(static/)"]

    A & I & R & D --> S
    S <--> DB
    S --> Z
    S --> REP
    UI <-->|"REST JSON"| S
```

---

## 2. Module Responsibilities

| File | Purpose |
| :--- | :--- |
| `app.py` | Zero-dependency `ThreadingHTTPServer`, static file server, REST API router, background wipe workers & Auto-Print trigger. |
| `core/db.py` | Thread-safe SQLite wrapper (`audit_logs` + `settings`), deterministic `canonical_record_hash()` SHA-256 generator. |
| `core/android_engine.py` | Discovers `adb` / `fastboot`, reads battery/storage/encryption/FRP/MDM status, executes authorised recovery/`fastboot -w` wipe and `adb reboot <mode>`. |
| `core/ios_engine.py` | Discovers iOS devices via `libimobiledevice`, checks battery/cycles/Find My/Supervision, executes authorised `idevicerestore --erase --latest` (normal & Recovery/DFU). |
| `core/usb_detector.py` | Cross-platform raw USB `VID:PID` scanner (`/sys/bus/usb/devices` on Linux, `Win32_PnPEntity` on Windows with `MI_xx` composite deduplication) for offline/locked/Recovery/DFU/Download devices. |
| `core/zebra_zpl.py` | Generates 203 & 300 DPI `50×25 mm` ZPL payloads (`^BC` Code 128 + `^BQ` QR), enumerates OS printers, sends RAW bytes via `ctypes.WinDLL("winspool.drv")`, TCP `9100`, or Linux USB/CUPS. |
| `core/qr_svg.py` | Pure-Python ISO/IEC 18004 QR Code encoder (Reed-Solomon GF(256), 8-mask evaluation, 4-module quiet zone) powering 1:1 vector `50×25 mm` stickers & A4 audit reports. |
| `core/updater.py` | Built-in GitHub Releases version checker (`specinfoproject/phone-wipe`) + 1-click official Google `ADB/Fastboot` updater (with safe `adb kill-server` unlock on Windows). |
| `core/demo_engine.py` | Interactive 5-port USB-C simulator (`demo-port-01..05`) including live simulation switcher for `offline_charging`, `ios_recovery`, `android_fastboot`, and `samsung_download`. |
| `core/reports.py` | Printable A4 HTML audit certificate (`NIST SP 800-88 Rev. 1 Aligned` notice) and RFC 4180 CSV exporter. |

---

## 3. SQLite Schema (`data/audit.db`)

* **`audit_logs`**: `id`, `batch_id`, `timestamp_utc`, `port_label`, `platform`, `make_model`, `storage_gb`, `os_version`, `serial_number`, `imei`, `battery_health_pct`, `battery_cycles`, `encryption_state`, `lock_status`, `grade`, `wipe_method`, `wipe_status` (`AUDITED` / `WIPED & VERIFIED` / `BLOCKED_LOCKED`), `sha256_hash`, `zpl_printed`, `is_demo`.
* **`settings`**: key-value store for `printer_mode`, `windows_printer_name`, `tcp_host`, `tcp_port`, `linux_device_or_queue`, `dpi`, `auto_print_on_wipe`, `operator_tag`, `active_batch_id`, `demo_mode`, `check_updates_on_startup`.

---

## 4. Local HTTP REST API (`127.0.0.1:8765`)

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/state` | Returns active USB-C & Demo devices, tool availability, Zebra settings, session wipe counter, logs & latest auto-sticker payload. |
| `GET` | `/api/printers` | Lists installed Windows printers (`Get-Printer`/`wmic`) or Linux USB/CUPS queues. |
| `GET` / `POST` | `/api/settings` | Reads or updates Zebra printer & Demo Lab settings. |
| `POST` | `/api/device/grade` | Updates cosmetic grade (`A`, `B`, `C`) for a connected device card. |
| `POST` | `/api/wipe` | Starts authorised wipe (`202 Accepted`). Returns `403 Forbidden` if `lock_status == "LOCKED"` (no bypass), `409 Conflict` if `OFFLINE / CHARGING` or `GUIDANCE_NEEDED`. |
| `POST` | `/api/android/reboot` | Reboots an authorised Android device into `recovery`, `bootloader`, or `download` mode via ADB. |
| `POST` | `/api/zebra/preview` | Returns `50×25 mm` raw ZPL and normalized label fields for 1:1 SVG preview. |
| `POST` | `/api/zebra/print` | Dispatches raw `50×25 mm` ZPL to configured Zebra transport (`windows_raw`, `tcp_raw`, `linux_usb_cups`, or `browser_50x25`). |
| `POST` | `/api/demo/toggle` | Toggles Demo Lab visibility. |
| `POST` | `/api/demo/reset` | Resets Demo Lab slots `PORT 01..05`. |
| `POST` | `/api/demo/port05_mode` | Switches `PORT 05` simulator between `offline_charging`, `ios_recovery`, `android_fastboot`, and `samsung_download`. |
| `GET` | `/api/report/<audit_id>` | Serves printable A4 HTML audit certificate for `<audit_id>`. |
| `GET` | `/api/batches` | Lists distinct `batch_id` lots in SQLite with total & wiped device counts. |
| `GET` | `/api/audit` | Queries audit records (`?scope=today\|batch\|session\|date_range\|all&batch_id=...&exclude_demo=1&only_wiped=1`). |
| `GET` | `/api/export/csv` | Downloads unlimited filtered CSV (`specinfo-phonewipe-today-*.csv`, `specinfo-phonewipe-batch-*.csv`, etc.). |
| `GET` | `/api/changelog` | Returns local `CHANGELOG.md` contents for offline viewing inside the Updates modal. |
| `GET` | `/api/update/check` | Checks `api.github.com/repos/specinfoproject/phone-wipe/releases/latest` on explicit user request (or opt-in startup check). |
| `POST` | `/api/update/adb` | Downloads/updates official Google Platform Tools (`adb`/`fastboot`) into `./bin/platform-tools/`. |
| `POST` | `/api/shutdown` | Cleanly stops the background HTTP server when clicked from `--app` window (`⏻ Quit`). |

---

## 5. Automated Test Suite

```bash
python3 -m unittest discover -s tests -v
```
All tests run against an isolated temporary SQLite database and ephemeral loopback HTTP port with zero external network calls.
