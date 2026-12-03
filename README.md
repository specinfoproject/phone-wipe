# 📱 SpecInfo PhoneWipe — Open-Source USB-C Phone Audit, Wipe & Zebra 50×25mm ZPL Workbench

![License](https://img.shields.io/badge/License-MIT-334155) ![Offline](https://img.shields.io/badge/Architecture-100%25%20Offline%20%2F%20Zero--Cloud-0ea5e9) ![Legal](https://img.shields.io/badge/Compliance-White--Hat%20No%20Bypass-22c55e) ![Zebra](https://img.shields.io/badge/Zebra%20ZPL-50x25mm%20(5x2.5cm)-f59e0b)

**SpecInfo PhoneWipe** is a free, zero-dependency, offline desktop web dashboard (`http://127.0.0.1:8765`) for **authorised USB-C smartphone & tablet auditing, cryptographic wiping (Android, iOS & iPadOS), SHA-256 audit logging, and instant Zebra 50×25 mm (5×2.5 cm) thermal sticker printing** (automatically switching barcode label between `IMEI:` for cellular phones and `SN:` for Wi-Fi tablets/iPads).

Built for UK & global refurbishment benches, repair workshops, and homelabs on **Windows 10/11** and **Linux** using pure Python 3 standard library (zero `pip install` required).

---

## 🛡️ Strict White-Hat Legal Policy (No Bypasses)

SpecInfo PhoneWipe performs **authorised diagnostics and legitimate cryptographic erasure only**:
- ✅ **What it does:** Detects connected USB-C phones (including raw USB `VID:PID` detection for powered-off charging phones, PIN-locked screens, iOS Recovery/DFU `05ac:1281`/`1227`, Android Fastboot `18d1:4ee0`, and Samsung Download `04e8:685d` with bench key-combo guidance), reads battery health/cycles & serial/IMEI, checks lock state (Google account/FRP, MDM supervision, Apple Find My), runs authorised factory/fastboot/IPSW clean wipe, creates a SHA-256 audit report (HTML/PDF + CSV), and prints a **50×25 mm Zebra sticker**.
- ❌ **What it NEVER does:** There are **zero** FRP bypasses, Knox/KG bypasses, iCloud/Find My bypasses, or MDM bypasses. Any locked device is clearly flagged **`Owner Unlock Required (No Bypass)`** and wiping is blocked (`HTTP 403`).

---

## 🚀 Quick Start (Windows 10/11 & Linux)

### Option 1 — Windows Zero-Install Portable (`SpecInfo-PhoneWipe.exe`, Recommended)
1. Download & extract **`SpecInfo-PhoneWipe-Windows-Portable-v1.1.zip`** (or build locally with `python3 scripts/build_windows_portable.py`).
2. Double-click **`SpecInfo-PhoneWipe.exe`**.
3. No Python installation and no manual ADB setup required — official **Python 3.12 Embeddable**, **`adb.exe`**, and **`fastboot.exe`** are already bundled inside `runtime/` and `bin/platform-tools/`.
4. Opens as a clean frameless app window (`msedge --app` / `chrome --app`), with a built-in **`v1.1.0 • Check Updates`** button (zero background tracking by default, optional startup check opt-in + 1-click Google ADB updater) and a **`⏻ Quit`** button in the top bar.

### Option 2 — Windows from Source (`Start-SpecInfo-PhoneWipe.bat`)
1. Install **Python 3.10+** (check *"Add Python to PATH"*).
2. Double-click **`Start-SpecInfo-PhoneWipe.bat`**.
3. Your browser/app window opens **`http://127.0.0.1:8765`** with **Demo Lab** enabled so you can immediately test the full workflow and Zebra `50×25 mm` sticker preview/printing.
4. Optional for physical Android phones: run `python scripts\fetch_platform_tools.py` to download official Google `adb.exe` & `fastboot.exe` into `.\bin\platform-tools\`.

### Option 3 — Linux / macOS
```bash
chmod +x start.sh
./start.sh
```
*(Or `python3 app.py --no-browser` for headless testing.)*

---

## 📲 On-Device Preparation (If Status Shows `OFFLINE / CHARGING`)

Smartphones default to charge-only mode over USB-C. Toggle **`Demo Lab: ON` → `OFF`** when connecting real hardware, then:
- **Android (Samsung, Pixel, Xiaomi, Motorola, OnePlus):**
  1. Set the USB notification mode to **File transfer / Android Auto (MTP)**.
  2. Go to **Settings → About phone → tap Build number 7×**, then open **Developer options → enable USB debugging** *(on **Samsung One UI 6/7**, first turn OFF **Settings → Security & privacy → Auto Blocker** if USB debugging is greyed out; on **Xiaomi**, also enable **USB debugging (Security settings)**)*.
  3. Tap **Always allow → Allow** on the phone prompt, and sign out of **Google / Samsung / Xiaomi accounts** before clicking `Wipe`.
- **iPhone / iPad:** Unlock screen → tap **Trust** + enter passcode, and sign out of **Apple ID / Find My** before wiping *(or hold **Side Button** while plugging USB-C for PIN-free Recovery Mode `05ac:1281`)*.

---

## 🏷️ Zebra 50×25 mm (5×2.5 cm) Sticker Printing

Install any Zebra thermal printer (**GK420d, ZD220, ZD420, ZD421, LP2844**) normally in Windows or CUPS, open **`🖨️ Zebra 50×25mm`** in the top bar, and pick your transport:
- **Windows Installed Printer (RAW ZPL Spooler):** Zero extra drivers/packages — sends raw ZPL (`^XA ... ^XZ`) straight to `winspool.drv` (`RAW` datatype).
- **Network Zebra (TCP Port 9100):** Direct LAN socket to Zebra IP.
- **Linux USB / CUPS:** `/dev/usb/lp0` or `lp -d <queue> -o raw`.
- **Browser 50×25mm Preview:** Generates a 1:1 proportional vector `<svg viewBox="0 0 400 200">` sticker with scannable **Code 128 + ISO/IEC 18004 QR Code** printable from any browser (`@page { size: 50mm 25mm; }`).

Enable **`Auto-print 50×25 mm sticker immediately after verified wipe`** so Zebra automatically spits out the back-cover sticker as soon as a phone finishes wiping.

---

## 📚 Documentation & Changelog (`docs/` & `CHANGELOG.md`)

* 📋 **[CHANGELOG.md](./CHANGELOG.md)** — full version history, newly implemented features, fixes & planned `[Unreleased]` roadmap.
* 🇵🇱 **[Instrukcja Instalacji, Obsługi i Druku Zebra 50×25 mm (PL)](./docs/INSTALACJA_I_OBSLUGA_PL.md)** — wymagania na Windows 10/11 i Linux, kalibracja Zebry, kombinacje przycisków dla wyłączonych/zablokowanych telefonów i tabletów oraz rozwiązywanie problemów.
* 🇬🇧 **[Windows, Linux & Zebra 50×25mm Setup Guide (EN)](./docs/WINDOWS_AND_ZEBRA_SETUP_EN.md)** — full bench operator manual, `VID:PID` hardware boot modes (`05ac:1281`, `05ac:1227`, `18d1:4ee0`, `04e8:685d`) & compliance rules.
* 🏗️ **[Architecture, SQLite Schema & Local REST API](./docs/ARCHITECTURE_AND_API.md)** — system diagram, module map, endpoints & test suite instructions.

---

## ❤️ Voluntary Support (100% Free Forever)

Commercial ITAD platforms charge per-wipe fees. SpecInfo PhoneWipe is MIT-licensed and completely free offline software with zero locked features. If it saves your workshop time or licensing costs:
- ❤️ **Monthly / One-Time Supporter (Payhip UK):** [payhip.com/b/p9U7E](https://payhip.com/b/p9U7E)
- ☕ **Payhip UK Store:** [payhip.com/SpecInfo](https://payhip.com/SpecInfo)
- 🛠️ **SpecInfo Engineering Store:** [specinfo.org/store/](https://specinfo.org/store/)
- ⭐ **GitHub:** [github.com/specinfoproject](https://github.com/specinfoproject)
