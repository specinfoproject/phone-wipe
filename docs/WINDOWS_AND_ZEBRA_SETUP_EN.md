# 📱 SpecInfo PhoneWipe — Windows, Linux & Zebra 50×25mm Setup Guide

> **Version:** 1.1 (MIT Open Source • 100% Offline • Zero-Cloud)  
> **Compliance:** Strictly White-Hat Authorised Diagnostics & Cryptographic Erasure (**zero FRP / Knox / Find My / MDM bypasses**).

---

## 1. Requirements & Installation

SpecInfo PhoneWipe runs on **pure Python 3 standard library** — **no `pip install` is required**.

### Zero-Install Windows Portable (`SpecInfo-PhoneWipe-Windows-Portable-v1.1.zip`)
1. Extract the ZIP to any folder (e.g., `C:\SpecInfo-PhoneWipe\`) and double-click **`SpecInfo-PhoneWipe.exe`**.
2. **Nothing to install for Python or Android ADB:** official Python 3.12 Embeddable (`runtime/`) and Google `adb.exe` / `fastboot.exe` (`bin/platform-tools/`) are pre-bundled.
3. Launches cleanly without a background console window as a frameless desktop window (`msedge --app` / `chrome --app`), includes a built-in **`v1.1.0 • Check Updates`** dialog (with optional startup check & 1-click Google ADB updater), and exits cleanly via the top-right **`⏻ Quit`** button.
4. For physical printers/phones on Windows: install your Zebra driver (if using USB instead of LAN `9100`), vendor Android USB drivers if needed, and **Apple Devices** / `libimobiledevice` if servicing iOS devices.

### Windows 10 / 11 from Source (UK Workshop Standard)
1. **Python 3.10+** from [python.org/downloads/windows](https://www.python.org/downloads/windows/) — tick **`[✓] Add python.exe to PATH`** on the first screen of the installer.
2. **Zebra Thermal Printer Driver** (e.g. *ZDesigner ZD421 / GK420d / ZD220*) installed in Windows *Printers & scanners* (not required if printing over LAN port `9100`).
3. **Android USB-C Tools (optional for physical phones):**
   ```bat
   python scripts\fetch_platform_tools.py
   ```
   Downloads official Google `adb.exe` & `fastboot.exe` into `.\bin\platform-tools\`. Install *Samsung Android USB Driver* or *Google USB Driver* if Windows Update does not install them automatically.
4. **iOS USB-C / Lightning Tools (optional for physical iPhones):**
   * Install **Apple Devices** from Microsoft Store (or **iTunes**) for the official Apple Mobile Device USB Driver.
   * Place **`libimobiledevice`** Windows binaries (`idevice_id.exe`, `ideviceinfo.exe`, `idevicerestore.exe`) in your system `PATH`.

### Linux / macOS
```bash
chmod +x start.sh
./start.sh
```
For physical phones install `android-tools` (`adb`, `fastboot`) and `libimobiledevice` / `idevicerestore` via your distribution package manager.

---

## 2. Zebra 50×25 mm (5×2.5 cm) Thermal Sticker Setup

Open **`🖨️ Zebra 50×25mm`** in the top bar:

1. **Choose Transport Mode:**
   * **`Windows Installed Printer (RAW ZPL Spooler)`** — transmits raw ZPL (`^XA ... ^XZ`) directly through `winspool.drv` (`RAW` datatype) via `ctypes`. Zero third-party Python packages needed.
   * **`Network Zebra Printer (TCP Socket Port 9100)`** — direct TCP socket to your Zebra printer IP.
   * **`Linux USB (/dev/usb/lp0) or CUPS Raw Queue`** — writes raw ZPL directly to `/dev/usb/lp*` or `lp -d <queue> -o raw`.
   * **`Browser 50×25mm Preview / Universal System Print`** — renders a 1:1 scannable **Code 128 SVG** sticker printable on any thermal/label printer via `@page { size: 50mm 25mm; }`.
2. **Select DPI:**
   * `203 DPI` (`8 dots/mm`) → `^PW400`, `^LL200`
   * `300 DPI` (`12 dots/mm`) → `^PW600`, `^LL300`
3. **Enable Auto-Print:**
   * Tick **`Auto-print 50×25 mm sticker immediately after verified wipe`** so each finished device automatically outputs its back-cover sticker containing Model, Storage, `WIPED OK`, Code 128 Barcode (`IMEI`/`SN`), Verification QR (`^BQ`), Battery Health/Cycles, Lock Check, Grade (`A/B/C`), Timestamp & Operator ID.
4. **Windows Media Calibration Tip:**
   * Set the label stock size in *ZDesigner Printing Preferences* to `50 mm × 25 mm` and run a single media gap calibration (*Feed* button hold / *SmartCalibrate*) to avoid blank label skips.

---

## 3. Powered-Off, PIN-Locked & Hardware Boot Modes (`VID:PID`)

A completely powered-off phone plugged into USB-C only enters **offline battery charging**. SpecInfo PhoneWipe inspects raw USB `VID:PID` descriptors (`core/usb_detector.py`) and guides the bench technician into authorised, PIN-free wipe modes:

| Device State / Mode | USB `VID:PID` | Card Status | Bench Action |
| :--- | :---: | :--- | :--- |
| **iPhone / iPad Recovery Mode** | `05ac:1281` | `RECOVERY_READY` | Hold **Side Button** while plugging USB-C → click **`Start Recovery Wipe (No PIN)`** for signed IPSW restore. |
| **iPhone / iPad DFU Mode** | `05ac:1227` | `RECOVERY_READY` | Ready for signed IPSW clean restore without screen PIN. |
| **iPhone Untrusted / Screen Locked** | `05ac:12a8` | `GUIDANCE_NEEDED` | Unlock screen & tap *Trust*, or enter Recovery Mode via Side Button. |
| **Android Fastboot / Bootloader** | `18d1:4ee0` | `READY` / `RECOVERY_READY` | Hold **Vol-** while plugging USB-C → run `fastboot -w`. |
| **Samsung Download / Odin Mode** | `04e8:685d` | `GUIDANCE_NEEDED` | Hold **Vol- + Power (7s)** to reboot, then immediately hold **Vol+ + Power** (with USB-C plugged in) → *Wipe data/factory reset*. |
| **Offline Charging / ADB Off** | `04e8` / `18d1` / `2717` / `22d9` / `22b8` / etc. | `OFFLINE / CHARGING` | Power on & enable USB Debugging, or use the vendor Recovery/Fastboot key combo shown on the card. |

---

## 4. Audit Logs, SHA-256 Verification & White-Hat Compliance

* Every completed wipe writes a canonical record into local SQLite (`data/audit.db`) sealed with a **SHA-256 digest** over all hardware, lock, grade, and timestamp fields.
* Export individual printable **A4 Audit Reports** (`Audit PDF`) or full batch **CSV** (`Export Batch CSV`) for ERP, Back Market, or eBay Refurbished workflows.
* **No Bypasses:** Devices with active **Google Account (FRP)**, **Apple Find My**, or **MDM Supervision / Device Owner** are strictly blocked (`HTTP 403` — `Owner Unlock Required (No Bypass)`).
