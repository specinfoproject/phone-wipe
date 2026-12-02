"""iOS USB-C / Lightning discovery, audit & authorised IPSW clean restore (no bypasses)."""

from __future__ import annotations

import os
import shutil
import subprocess
from typing import Any, Callable, Dict, List

APPLE_PRODUCT_MAP: Dict[str, str] = {
    # iPhones
    "iPhone12,1": "iPhone 11",
    "iPhone12,3": "iPhone 11 Pro",
    "iPhone12,5": "iPhone 11 Pro Max",
    "iPhone13,2": "iPhone 12",
    "iPhone13,3": "iPhone 12 Pro",
    "iPhone13,4": "iPhone 12 Pro Max",
    "iPhone14,5": "iPhone 13",
    "iPhone14,2": "iPhone 13 Pro",
    "iPhone14,3": "iPhone 13 Pro Max",
    "iPhone14,6": "iPhone SE (3rd Gen)",
    "iPhone14,7": "iPhone 14",
    "iPhone14,8": "iPhone 14 Plus",
    "iPhone15,2": "iPhone 14 Pro",
    "iPhone15,3": "iPhone 14 Pro Max",
    "iPhone15,4": "iPhone 15",
    "iPhone15,5": "iPhone 15 Plus",
    "iPhone16,1": "iPhone 15 Pro",
    "iPhone16,2": "iPhone 15 Pro Max",
    "iPhone17,1": "iPhone 16 Pro",
    "iPhone17,2": "iPhone 16 Pro Max",
    "iPhone17,3": "iPhone 16",
    "iPhone17,4": "iPhone 16 Plus",
    "iPhone17,5": "iPhone 16e",
    # iPads (Standard, mini, Air, Pro)
    "iPad11,6": "iPad (8th Gen)",
    "iPad11,7": "iPad (8th Gen Cellular)",
    "iPad12,1": "iPad (9th Gen)",
    "iPad12,2": "iPad (9th Gen Cellular)",
    "iPad13,18": "iPad (10th Gen USB-C)",
    "iPad13,19": "iPad (10th Gen Cellular)",
    "iPad14,1": "iPad mini (6th Gen)",
    "iPad14,2": "iPad mini (6th Gen Cellular)",
    "iPad16,1": "iPad mini (A17 Pro)",
    "iPad16,2": "iPad mini (A17 Pro Cellular)",
    "iPad13,1": "iPad Air (4th Gen)",
    "iPad13,2": "iPad Air (4th Gen Cellular)",
    "iPad13,16": "iPad Air (5th Gen M1)",
    "iPad13,17": "iPad Air (5th Gen M1 Cellular)",
    "iPad14,8": "iPad Air 11\" (M2)",
    "iPad14,9": "iPad Air 11\" (M2 Cellular)",
    "iPad14,10": "iPad Air 13\" (M2)",
    "iPad14,11": "iPad Air 13\" (M2 Cellular)",
    "iPad13,4": "iPad Pro 11\" (3rd Gen M1)",
    "iPad13,8": "iPad Pro 12.9\" (5th Gen M1)",
    "iPad14,3": "iPad Pro 11\" (4th Gen M2)",
    "iPad14,5": "iPad Pro 12.9\" (6th Gen M2)",
    "iPad16,3": "iPad Pro 11\" (M4)",
    "iPad16,4": "iPad Pro 11\" (M4 Cellular)",
    "iPad16,5": "iPad Pro 13\" (M4)",
    "iPad16,6": "iPad Pro 13\" (M4 Cellular)",
}


def _run_cmd(cmd: List[str], timeout: float = 5.0) -> subprocess.CompletedProcess[str]:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=flags)


def _parse_kv(output: str) -> Dict[str, str]:
    data: Dict[str, str] = {}
    for line in output.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            data[k.strip()] = v.strip()
    return data


def scan_ios_devices() -> Dict[str, Any]:
    """Detect connected iPhones/iPads via libimobiledevice CLI if installed."""
    idevice_id = shutil.which("idevice_id")
    ideviceinfo = shutil.which("ideviceinfo")
    idevicerestore = shutil.which("idevicerestore")
    pymobile = shutil.which("pymobiledevice3")

    devices: List[Dict[str, Any]] = []

    if idevice_id and ideviceinfo:
        try:
            res = _run_cmd([idevice_id, "-l"], timeout=4.0)
            if res.returncode == 0:
                udids = [u.strip() for u in res.stdout.splitlines() if u.strip()]
                for idx, udid in enumerate(udids, start=1):
                    info_res = _run_cmd([ideviceinfo, "-u", udid], timeout=4.0)
                    info = _parse_kv(info_res.stdout) if info_res.returncode == 0 else {}
                    ptype = info.get("ProductType", "iPhone")
                    model_name = APPLE_PRODUCT_MAP.get(ptype, ptype)
                    os_ver = info.get("ProductVersion", "?")
                    serial = info.get("SerialNumber", udid[:12])
                    imei = info.get("InternationalMobileEquipmentIdentity", "N/A")
                    supervised = info.get("IsSupervised", "false").lower() == "true"

                    # Battery domain
                    bat_res = _run_cmd(
                        [ideviceinfo, "-u", udid, "-q", "com.apple.mobile.battery"],
                        timeout=3.0,
                    )
                    bat_info = _parse_kv(bat_res.stdout) if bat_res.returncode == 0 else {}
                    cycles = bat_info.get("BatteryCycleCount", "N/A")
                    cap = bat_info.get("BatteryCurrentCapacity", "N/A")
                    health = f"{cap}%" if cap != "N/A" else "N/A"

                    # Find My / Activation check (white-hat: block wipe if active)
                    fmip_res = _run_cmd(
                        [ideviceinfo, "-u", udid, "-q", "com.apple.fmip"], timeout=3.0
                    )
                    fmip_info = _parse_kv(fmip_res.stdout) if fmip_res.returncode == 0 else {}
                    fmip_on = fmip_info.get("IsAssociated", "false").lower() == "true"

                    lock_reasons: List[str] = []
                    if fmip_on:
                        lock_reasons.append("Find My: ON (Blocked)")
                    if supervised:
                        lock_reasons.append("MDM: Supervised")

                    is_locked = bool(lock_reasons)
                    is_ipad = ptype.lower().startswith("ipad") or model_name.lower().startswith("ipad")
                    os_prefix = "iPadOS" if is_ipad else "iOS"
                    devices.append(
                        {
                            "id": f"ios-{udid}",
                            "port_label": f"{os_prefix} {idx:02d} • USB",
                            "platform": "ios",
                            "make_model": model_name,
                            "storage_gb": "N/A",
                            "os_version": f"{os_prefix} {os_ver}",
                            "serial_number": serial,
                            "imei": imei,
                            "battery_health_pct": health,
                            "battery_cycles": cycles,
                            "encryption_state": "Data Protection AES",
                            "lock_status": "LOCKED" if is_locked else "CLEAR",
                            "lock_detail": " / ".join(lock_reasons) if is_locked else "Find My OFF / No MDM",
                            "grade": "A",
                            "status": "LOCKED" if is_locked else "READY",
                            "progress": 0,
                            "wipe_method": "IPSW Clean Restore via USB-C",
                            "audit_id": None,
                            "sha256_hash": "",
                            "udid": udid,
                            "is_demo": False,
                        }
                    )
        except Exception:
            pass

    return {
        "ios_tools_found": bool((idevice_id and ideviceinfo) or pymobile),
        "idevicerestore_found": bool(idevicerestore),
        "devices": devices,
    }


def _run_idevicerestore(extra_args: List[str], label: str, log_cb: Callable[[str], None]) -> str:
    """Invoke idevicerestore cleanly for authorised IPSW clean restore (no bypasses)."""
    idevicerestore = shutil.which("idevicerestore")
    if not idevicerestore:
        raise RuntimeError(
            "idevicerestore not found in PATH. Install libimobiledevice/idevicerestore to wipe iOS devices."
        )
    log_cb(f"iOS {label}: starting signed IPSW clean restore via USB...")
    res = _run_cmd([idevicerestore, "--erase", "--latest", *extra_args], timeout=300.0)
    if res.returncode != 0:
        err = (res.stderr or res.stdout or "").strip().splitlines()[-1:]
        raise RuntimeError(f"idevicerestore failed: {err[0] if err else 'exit != 0'}")
    return "Signed IPSW Clean Restore (Cryptographic Erase)"


def wipe_ios_device(udid: str, log_cb: Callable[[str], None]) -> str:
    """Perform an authorised iOS clean restore for a trusted/unlocked iOS device."""
    return _run_idevicerestore(["-u", udid], f"{udid[:10]}...", log_cb)


def wipe_ios_recovery_device(ecid_or_serial: str | None, log_cb: Callable[[str], None]) -> str:
    """Perform an authorised iOS clean restore for a device already in Recovery/DFU mode."""
    label = f"Recovery/DFU ({ecid_or_serial})" if ecid_or_serial else "Recovery/DFU"
    return _run_idevicerestore([], label, log_cb)
