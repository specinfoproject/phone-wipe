"""Raw USB VID:PID detector for powered-off, PIN-locked, Recovery, DFU & Download Mode phones."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

# Known mobile USB Vendor IDs (lower-case 4-hex)
MOBILE_VENDORS: Dict[str, str] = {
    "05ac": "Apple",
    "04e8": "Samsung",
    "18d1": "Google / AOSP",
    "2717": "Xiaomi / Redmi / POCO",
    "22d9": "OnePlus / OPPO / Realme",
    "22b8": "Motorola",
    "0fce": "Sony",
    "12d1": "Huawei / Honor",
    "2b4c": "Nothing",
    "17ef": "Lenovo Tab",
    "1949": "Amazon Fire Tablet",
}

_WIN_PNP_RE = re.compile(
    r"USB\\VID_([0-9A-Fa-f]{4})&PID_([0-9A-Fa-f]{4})(&MI_[0-9A-Fa-f]{2})?\\([^\\\s]+)",
    re.IGNORECASE,
)

_GENERIC_USB_NAMES = {
    "usb composite device",
    "urządzenie kompozytowe usb",
    "remote ndis based internet sharing device",
    "samsung_android",
}


def _is_subinterface_noise_name(name: str) -> bool:
    low = (name or "").strip().lower()
    if low in _GENERIC_USB_NAMES:
        return True
    return any(
        tok in low
        for tok in (
            "remote ndis",
            "internet sharing",
            "usb serial",
            "(com",
            "modem",
            "adb interface",
        )
    )


def classify_usb_device(
    vid: str,
    pid: str,
    serial: str = "",
    product_name: str = "",
    manufacturer_name: str = "",
    port_index: int = 1,
    driver_missing: bool = False,
) -> Optional[Dict[str, Any]]:
    """Classify a raw USB VID:PID into an actionable mobile bench card."""
    v = vid.strip().lower()
    p = pid.strip().lower()
    if v not in MOBILE_VENDORS:
        return None

    brand = MOBILE_VENDORS[v]
    vid_pid = f"{v}:{p}"
    clean_serial = (serial or "").strip() or f"USB-{v.upper()}{p.upper()}-{port_index:02d}"
    raw_prod = (product_name or "").strip()
    prod = "" if _is_subinterface_noise_name(raw_prod) else raw_prod

    # Apple Inc. (05ac)
    if v == "05ac":
        if p == "1281":
            return {
                "id": f"usb-{v}-{p}-{clean_serial}",
                "port_label": f"USB {port_index:02d} • RECOVERY",
                "platform": "ios",
                "make_model": prod or "iPhone / iPad (Recovery Mode)",
                "storage_gb": "N/A",
                "os_version": "iOS Recovery",
                "serial_number": clean_serial,
                "imei": "N/A",
                "battery_health_pct": "N/A",
                "battery_cycles": "N/A",
                "encryption_state": "Data Protection AES",
                "lock_status": "CLEAR",
                "lock_detail": "Recovery Mode (Clean IPSW Wipe Ready • iCloud checked after boot)",
                "grade": "A",
                "status": "RECOVERY_READY",
                "progress": 0,
                "wipe_method": "IPSW Clean Restore via USB-C",
                "usb_vid_pid": vid_pid,
                "usb_mode": "ios_recovery",
                "operator_hint": "Ready for Clean IPSW Restore without screen PIN. Note: if Find My iCloud lock was enabled, Activation Lock appears after restore.",
                "audit_id": None,
                "sha256_hash": "",
                "udid": clean_serial,
                "is_demo": False,
            }
        if p == "1227":
            return {
                "id": f"usb-{v}-{p}-{clean_serial}",
                "port_label": f"USB {port_index:02d} • DFU",
                "platform": "ios",
                "make_model": prod or "iPhone / iPad (DFU Mode)",
                "storage_gb": "N/A",
                "os_version": "iOS DFU",
                "serial_number": clean_serial,
                "imei": "N/A",
                "battery_health_pct": "N/A",
                "battery_cycles": "N/A",
                "encryption_state": "Data Protection AES",
                "lock_status": "CLEAR",
                "lock_detail": "DFU Mode (Clean IPSW Wipe Ready • iCloud checked after boot)",
                "grade": "A",
                "status": "RECOVERY_READY",
                "progress": 0,
                "wipe_method": "IPSW Clean Restore via DFU",
                "usb_vid_pid": vid_pid,
                "usb_mode": "ios_dfu",
                "operator_hint": "DFU Mode detected. Ready for Clean IPSW Restore without screen PIN.",
                "audit_id": None,
                "sha256_hash": "",
                "udid": clean_serial,
                "is_demo": False,
            }
        if p in ("12a8", "12ab", "1290", "1292", "1294", "1297", "129a", "129f", "12a0"):
            return {
                "id": f"usb-{v}-{p}-{clean_serial}",
                "port_label": f"USB {port_index:02d} • UNTRUSTED",
                "platform": "ios",
                "make_model": prod or "iPhone / iPad (Screen Locked or Untrusted USB)",
                "storage_gb": "N/A",
                "os_version": "iOS USB",
                "serial_number": clean_serial,
                "imei": "N/A",
                "battery_health_pct": "N/A",
                "battery_cycles": "N/A",
                "encryption_state": "Locked / Untrusted",
                "lock_status": "GUIDANCE",
                "lock_detail": "Trust Prompt / Screen PIN Needed",
                "grade": "A",
                "status": "GUIDANCE_NEEDED",
                "progress": 0,
                "wipe_method": "Awaiting Trust or Recovery Mode",
                "usb_vid_pid": vid_pid,
                "usb_mode": "ios_untrusted",
                "operator_hint": "Unlock screen & tap 'Trust', OR hold Side Button while plugging USB-C to enter Recovery Mode for PIN-free wipe.",
                "audit_id": None,
                "sha256_hash": "",
                "udid": clean_serial,
                "is_demo": False,
            }
        # Ignore non-iOS Apple accessories (keyboards, mice, Ethernet adapters, etc.)
        return None

    # Samsung Electronics (04e8)
    if v == "04e8":
        if p == "685d":
            return {
                "id": f"usb-{v}-{p}-{clean_serial}",
                "port_label": f"USB {port_index:02d} • DOWNLOAD",
                "platform": "android",
                "make_model": prod or "Samsung Galaxy (Download / Odin Mode)",
                "storage_gb": "N/A",
                "os_version": "Download Mode",
                "serial_number": clean_serial,
                "imei": "N/A",
                "battery_health_pct": "N/A",
                "battery_cycles": "N/A",
                "encryption_state": "FBE Active",
                "lock_status": "GUIDANCE",
                "lock_detail": "Odin / Download Mode Active",
                "grade": "A",
                "status": "GUIDANCE_NEEDED",
                "progress": 0,
                "wipe_method": "Samsung Recovery Wipe",
                "usb_vid_pid": vid_pid,
                "usb_mode": "samsung_download",
                "operator_hint": "Download Mode active. For factory reset without PIN: hold Vol- + Power (7s) to restart, then immediately hold Vol+ + Power (with USB-C plugged in) -> Wipe data/factory reset.",
                "audit_id": None,
                "sha256_hash": "",
                "is_demo": False,
            }
        if p == "6863":
            return {
                "id": f"usb-{v}-{p}-{clean_serial}",
                "port_label": f"USB {port_index:02d} • RNDIS/TETHER",
                "platform": "android",
                "make_model": prod or "Samsung Galaxy (USB Tethering / RNDIS Mode)",
                "storage_gb": "N/A",
                "os_version": "Android RNDIS",
                "serial_number": clean_serial,
                "imei": "N/A",
                "battery_health_pct": "N/A",
                "battery_cycles": "N/A",
                "encryption_state": "Unknown (RNDIS Mode)",
                "lock_status": "GUIDANCE",
                "lock_detail": "Switch USB from Tethering to File Transfer",
                "grade": "A",
                "status": "GUIDANCE_NEEDED",
                "progress": 0,
                "wipe_method": "Switch to File Transfer + ADB",
                "usb_vid_pid": vid_pid,
                "usb_mode": "samsung_rndis",
                "operator_hint": "Phone is set to 'USB Tethering' (04e8:6863), which turns off ADB! Pull down the USB notification on the phone and select 'Transferring files / Android Auto' (04e8:6860).",
                "audit_id": None,
                "sha256_hash": "",
                "is_demo": False,
            }
        drv_hint = (
            "Windows Device Manager shows missing ADB USB Driver (Code 28)! Install official 'Samsung Android USB Driver' (or Windows Update -> Optional Driver Updates), then reconnect."
            if driver_missing
            else "If ON: set USB to File Transfer, turn OFF Auto Blocker (One UI 6/7 Security & Privacy), enable USB Debugging & tap Allow (on Windows also ensure Samsung USB Driver is installed). If OFF/PIN-locked: hold Vol+ + Power (with USB-C plugged in) -> Wipe data/factory reset."
        )
        return {
            "id": f"usb-{v}-{p}-{clean_serial}",
            "port_label": f"USB {port_index:02d} • OFFLINE/MTP",
            "platform": "android",
            "make_model": prod or "Samsung Galaxy (MTP / Offline / ADB Not Active)",
            "storage_gb": "N/A",
            "os_version": "Android USB",
            "serial_number": clean_serial,
            "imei": "N/A",
            "battery_health_pct": "N/A",
            "battery_cycles": "N/A",
            "encryption_state": "Unknown (ADB Off)",
            "lock_status": "GUIDANCE",
            "lock_detail": "Windows ADB Driver Missing (Code 28)" if driver_missing else "Awaiting ADB / USB Driver",
            "grade": "A",
            "status": "GUIDANCE_NEEDED" if driver_missing else "OFFLINE / CHARGING",
            "progress": 0,
            "wipe_method": "Recovery / Authorised ADB",
            "usb_vid_pid": vid_pid,
            "usb_mode": "samsung_offline",
            "operator_hint": drv_hint,
            "audit_id": None,
            "sha256_hash": "",
            "is_demo": False,
        }

    # Google / AOSP (18d1)
    if v == "18d1":
        if p in ("4ee0", "d00d"):
            return {
                "id": f"usb-{v}-{p}-{clean_serial}",
                "port_label": f"USB {port_index:02d} • FASTBOOT",
                "platform": "android",
                "make_model": prod or "Android Bootloader / Fastboot",
                "storage_gb": "N/A",
                "os_version": "Fastboot USB",
                "serial_number": clean_serial,
                "imei": "N/A",
                "battery_health_pct": "N/A",
                "battery_cycles": "N/A",
                "encryption_state": "FBE",
                "lock_status": "CLEAR",
                "lock_detail": "Fastboot Detected (Install/Check platform-tools)",
                "grade": "A",
                "status": "GUIDANCE_NEEDED",
                "progress": 0,
                "wipe_method": "fastboot -w (Cryptographic Erase)",
                "usb_vid_pid": vid_pid,
                "usb_mode": "android_fastboot",
                "operator_hint": "Bootloader / Fastboot USB interface detected. Ensure Google platform-tools (fastboot) is installed via scripts/fetch_platform_tools.py.",
                "audit_id": None,
                "sha256_hash": "",
                "is_demo": False,
            }
        if p == "d001":
            return {
                "id": f"usb-{v}-{p}-{clean_serial}",
                "port_label": f"USB {port_index:02d} • RECOVERY",
                "platform": "android",
                "make_model": prod or "Android Recovery / Sideload Mode",
                "storage_gb": "N/A",
                "os_version": "Recovery USB",
                "serial_number": clean_serial,
                "imei": "N/A",
                "battery_health_pct": "N/A",
                "battery_cycles": "N/A",
                "encryption_state": "FBE",
                "lock_status": "GUIDANCE",
                "lock_detail": "On-Device Recovery Menu",
                "grade": "A",
                "status": "GUIDANCE_NEEDED",
                "progress": 0,
                "wipe_method": "On-Device Recovery Wipe",
                "usb_vid_pid": vid_pid,
                "usb_mode": "android_recovery",
                "operator_hint": "Android Recovery detected on phone screen -> select 'Wipe data/factory reset' using volume & power keys.",
                "audit_id": None,
                "sha256_hash": "",
                "is_demo": False,
            }
        return {
            "id": f"usb-{v}-{p}-{clean_serial}",
            "port_label": f"USB {port_index:02d} • OFFLINE/USB",
            "platform": "android",
            "make_model": prod or "Google Pixel / Android (Offline Charging or Locked)",
            "storage_gb": "N/A",
            "os_version": "Android USB",
            "serial_number": clean_serial,
            "imei": "N/A",
            "battery_health_pct": "N/A",
            "battery_cycles": "N/A",
            "encryption_state": "Unknown (ADB Off)",
            "lock_status": "GUIDANCE",
            "lock_detail": "Offline Charging / ADB Disabled",
            "grade": "A",
            "status": "OFFLINE / CHARGING",
            "progress": 0,
            "wipe_method": "Fastboot / Authorised ADB",
            "usb_vid_pid": vid_pid,
            "usb_mode": "android_offline",
            "operator_hint": "Phone is powered-off charging, screen-locked, or USB Debugging is OFF. Hold Vol- + Power while plugging USB-C for Fastboot/Recovery mode.",
            "audit_id": None,
            "sha256_hash": "",
            "is_demo": False,
        }

    # Other major Android vendors (Xiaomi, OnePlus/OPPO/Realme, Motorola, Sony, Huawei, Nothing)
    label_model = prod or f"{brand} Android (Offline Charging / Locked / ADB Off)"
    extra_xiaomi = " (on Xiaomi also enable 'USB debugging - Security settings')" if v == "2717" else ""
    return {
        "id": f"usb-{v}-{p}-{clean_serial}",
        "port_label": f"USB {port_index:02d} • OFFLINE/USB",
        "platform": "android",
        "make_model": label_model,
        "storage_gb": "N/A",
        "os_version": "Android USB",
        "serial_number": clean_serial,
        "imei": "N/A",
        "battery_health_pct": "N/A",
        "battery_cycles": "N/A",
        "encryption_state": "Unknown (ADB Off)",
        "lock_status": "GUIDANCE",
        "lock_detail": "Offline Charging / ADB Disabled",
        "grade": "A",
        "status": "OFFLINE / CHARGING",
        "progress": 0,
        "wipe_method": "Fastboot / Recovery",
        "usb_vid_pid": vid_pid,
        "usb_mode": "android_offline",
        "operator_hint": f"Set USB to File Transfer & enable Developer Options -> USB Debugging{extra_xiaomi}, OR hold Vol- + Power while plugging USB-C for Fastboot/Recovery mode.",
        "audit_id": None,
        "sha256_hash": "",
        "is_demo": False,
    }


def _read_sysfs_attr(dev_dir: Path, name: str) -> str:
    try:
        return (dev_dir / name).read_text(encoding="utf-8", errors="ignore").strip()
    except OSError:
        return ""


def _scan_linux_sysfs() -> List[Tuple[str, str, str, str, str, bool]]:
    """Read raw USB devices from /sys/bus/usb/devices without external tools."""
    root = Path("/sys/bus/usb/devices")
    if not root.is_dir():
        return []
    found: List[Tuple[str, str, str, str, str, bool]] = []
    seen_keys: Set[Tuple[str, str, str]] = set()
    try:
        entries = sorted(root.iterdir(), key=lambda p: p.name)
    except OSError:
        return []

    for dev_dir in entries:
        # Skip sub-interface directories like 1-2:1.0
        if ":" in dev_dir.name:
            continue
        vid = _read_sysfs_attr(dev_dir, "idVendor").lower()
        pid = _read_sysfs_attr(dev_dir, "idProduct").lower()
        if not vid or not pid:
            continue
        # Skip USB hubs (bDeviceClass == 09)
        if _read_sysfs_attr(dev_dir, "bDeviceClass") == "09":
            continue
        serial = _read_sysfs_attr(dev_dir, "serial")
        product = _read_sysfs_attr(dev_dir, "product")
        manufacturer = _read_sysfs_attr(dev_dir, "manufacturer")
        key = (vid, pid, serial or dev_dir.name)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        found.append((vid, pid, serial or dev_dir.name, product, manufacturer, False))
    return found


def parse_windows_pnp_entries(
    items: Iterable[Dict[str, Any]]
) -> List[Tuple[str, str, str, str, str, bool]]:
    """
    Parse Win32_PnPEntity records and deduplicate composite USB interfaces (MI_00, MI_01, ...)
    belonging to the same physical smartphone — even when Windows assigns bus IDs (6&...) to MI_xx.
    Also detects missing Windows ADB drivers (ConfigManagerErrorCode 28 / 1 / 18).
    """
    roots: List[Tuple[str, str, str, str]] = []
    children: List[Tuple[str, str, str, str]] = []
    driver_missing_vp: Set[Tuple[str, str]] = set()
    best_child_name: Dict[Tuple[str, str], str] = {}

    for item in items:
        pnp_id = str(item.get("PNPDeviceID") or "")
        name = str(item.get("Name") or "").strip()
        pnp_class = str(item.get("PNPClass") or "").strip().lower()
        err_code = int(item.get("ConfigManagerErrorCode") or 0)
        m = _WIN_PNP_RE.search(pnp_id)
        if not m:
            continue
        vid, pid, mi_part, inst = (
            m.group(1).lower(),
            m.group(2).lower(),
            m.group(3),
            m.group(4),
        )
        if err_code in (1, 18, 28):
            driver_missing_vp.add((vid, pid))
        # Network/Modem/Ports sub-functions (Remote NDIS #2, COM3, Modems) are never standalone phones
        if mi_part or pnp_class in ("net", "modem", "ports") or "remote ndis" in name.lower():
            children.append((vid, pid, inst, name))
            if name and not _is_subinterface_noise_name(name):
                best_child_name.setdefault((vid, pid), name)
        else:
            roots.append((vid, pid, inst, name))

    found: List[Tuple[str, str, str, str, str, bool]] = []
    seen_vp_roots: Set[Tuple[str, str]] = set()
    seen_keys: Set[Tuple[str, str, str]] = set()

    for vid, pid, inst, name in roots:
        base_inst = inst.split("&")[0] if "&" in inst else inst
        key = (vid, pid, base_inst.lower())
        if key in seen_keys:
            continue
        seen_keys.add(key)
        seen_vp_roots.add((vid, pid))
        serial = inst if "&" not in inst else ""
        chosen_name = best_child_name.get((vid, pid), "") if _is_subinterface_noise_name(name) else name
        found.append((vid, pid, serial, chosen_name, "", (vid, pid) in driver_missing_vp))

    # Fallback ONLY if a driver exposed MI_xx nodes with a real serial and no parent root node
    for vid, pid, inst, name in children:
        if (vid, pid) in seen_vp_roots or "remote ndis" in name.lower() or "(com" in name.lower():
            continue
        base_inst = inst.split("&")[0] if "&" in inst else inst
        key = (vid, pid, base_inst.lower())
        if key in seen_keys:
            continue
        seen_keys.add(key)
        serial = inst if "&" not in inst else ""
        found.append((vid, pid, serial, name, "", (vid, pid) in driver_missing_vp))

    return found


def _scan_windows_pnp() -> List[Tuple[str, str, str, str, str, bool]]:
    try:
        ps_cmd = (
            "Get-CimInstance Win32_PnPEntity | "
            "Where-Object { $_.PNPDeviceID -like 'USB\\VID_*' } | "
            "Select-Object Name, PNPDeviceID, PNPClass, ConfigManagerErrorCode | ConvertTo-Json -Compress"
        )
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            timeout=3.5,
            creationflags=flags,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return []
        parsed = json.loads(proc.stdout.strip())
        items = [parsed] if isinstance(parsed, dict) else list(parsed)
        return parse_windows_pnp_entries(items)
    except Exception:
        return []


def merge_usb_detections(
    active_devices: List[Dict[str, Any]],
    raw_entries: List[Any],
) -> List[Dict[str, Any]]:
    """
    Convert raw USB tuples to device cards while deduplicating phones already active
    in ADB, Fastboot, or libimobiledevice.
    """
    active_serials: Set[str] = {
        str(d.get("serial_number") or "").strip().lower()
        for d in active_devices
        if d.get("serial_number")
    }
    active_udids: Set[str] = {
        str(d.get("udid") or "").strip().lower()
        for d in active_devices
        if d.get("udid")
    }
    has_active_ios = any(d.get("platform") == "ios" and not d.get("is_demo") for d in active_devices)

    merged: List[Dict[str, Any]] = []
    idx = 1
    for entry in raw_entries:
        if len(entry) >= 6:
            vid, pid, serial, product, manufacturer, drv_missing = entry[:6]
        else:
            vid, pid, serial, product, manufacturer = entry[:5]
            drv_missing = False

        s_low = (serial or "").strip().lower()
        if s_low and (s_low in active_serials or s_low in active_udids):
            continue
        # Normal Apple USB PID 0x12a8 often uses UDID/non-matching serial; skip if iOS engine already sees an iPhone
        if vid.lower() == "05ac" and pid.lower() in ("12a8", "12ab") and has_active_ios:
            continue

        card = classify_usb_device(
            vid=vid,
            pid=pid,
            serial=serial,
            product_name=product,
            manufacturer_name=manufacturer,
            port_index=idx,
            driver_missing=bool(drv_missing),
        )
        if card is not None:
            merged.append(card)
            idx += 1
    return merged


def scan_raw_usb_mobile_devices(active_devices: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Scan local USB bus (Linux sysfs or Windows Win32_PnPEntity) and return non-duplicate mobile cards."""
    raw_entries = _scan_windows_pnp() if os.name == "nt" else _scan_linux_sysfs()
    return merge_usb_detections(active_devices, raw_entries)
