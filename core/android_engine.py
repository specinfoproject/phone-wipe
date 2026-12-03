"""Android USB-C discovery, telemetry audit, and authorised clean wipe (no bypasses)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional


def find_platform_tool(name: str, base_dir: Path) -> Optional[str]:
    """Locate adb / fastboot in local ./bin/platform-tools/ first, then PATH."""
    exe = f"{name}.exe" if os.name == "nt" else name
    candidates = [
        base_dir / "bin" / "platform-tools" / exe,
        base_dir / "bin" / exe,
    ]
    for cand in candidates:
        if cand.is_file():
            return str(cand)
    return shutil.which(exe) or shutil.which(name)


def _run_cmd(cmd: List[str], timeout: float = 5.0) -> subprocess.CompletedProcess[str]:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=flags)


def _adb_prop(adb_bin: str, serial: str, prop: str) -> str:
    try:
        res = _run_cmd([adb_bin, "-s", serial, "shell", "getprop", prop], timeout=3.0)
        return res.stdout.strip() if res.returncode == 0 else ""
    except Exception:
        return ""


def _parse_storage_gb(adb_bin: str, serial: str) -> str:
    try:
        res = _run_cmd([adb_bin, "-s", serial, "shell", "df", "-k", "/data"], timeout=3.0)
        if res.returncode != 0:
            return "N/A"
        lines = [ln for ln in res.stdout.splitlines() if ln.strip()]
        if len(lines) < 2:
            return "N/A"
        parts = lines[-1].split()
        kb_total = int(parts[1])
        gb_raw = kb_total / (1024 * 1024)
        for tier in (32, 64, 128, 256, 512, 1024):
            if gb_raw <= tier * 1.02:
                return f"{tier}GB"
        return f"{int(round(gb_raw))}GB"
    except Exception:
        return "N/A"


def _parse_imei(adb_bin: str, serial: str) -> str:
    """Read 15-digit IMEI on Android 10-15 via standard shell parcel call (fallback N/A for Wi-Fi tablets)."""
    for cmd_args in (
        ["service", "call", "iphonesubinfo", "1", "s16", "com.android.shell"],
        ["service", "call", "iphonesubinfo", "1"],
    ):
        try:
            res = _run_cmd([adb_bin, "-s", serial, "shell", *cmd_args], timeout=3.0)
            if res.returncode == 0 and "'" in res.stdout:
                chunks = re.findall(r"'([^']*)'", res.stdout)
                digits = re.sub(r"[^0-9]", "", "".join(chunks))
                if 14 <= len(digits) <= 16:
                    return digits[:15]
        except Exception:
            pass
    return "N/A"


SAMSUNG_MODEL_PREFIXES: Dict[str, str] = {
    "SM-S938": "Samsung Galaxy S25 Ultra",
    "SM-S936": "Samsung Galaxy S25+",
    "SM-S931": "Samsung Galaxy S25",
    "SM-S928": "Samsung Galaxy S24 Ultra",
    "SM-S926": "Samsung Galaxy S24+",
    "SM-S921": "Samsung Galaxy S24",
    "SM-S721": "Samsung Galaxy S24 FE",
    "SM-S918": "Samsung Galaxy S23 Ultra",
    "SM-S916": "Samsung Galaxy S23+",
    "SM-S911": "Samsung Galaxy S23",
    "SM-S711": "Samsung Galaxy S23 FE",
    "SM-S908": "Samsung Galaxy S22 Ultra",
    "SM-S906": "Samsung Galaxy S22+",
    "SM-S901": "Samsung Galaxy S22",
    "SM-G998": "Samsung Galaxy S21 Ultra",
    "SM-G996": "Samsung Galaxy S21+",
    "SM-G991": "Samsung Galaxy S21",
    "SM-G990": "Samsung Galaxy S21 FE",
    "SM-A556": "Samsung Galaxy A55 5G",
    "SM-A546": "Samsung Galaxy A54 5G",
    "SM-A536": "Samsung Galaxy A53 5G",
    "SM-A528": "Samsung Galaxy A52s 5G",
    "SM-A356": "Samsung Galaxy A35 5G",
    "SM-A346": "Samsung Galaxy A34 5G",
    "SM-A256": "Samsung Galaxy A25 5G",
    "SM-A156": "Samsung Galaxy A15 5G",
    "SM-A155": "Samsung Galaxy A15",
    "SM-F956": "Samsung Galaxy Z Fold6",
    "SM-F946": "Samsung Galaxy Z Fold5",
    "SM-F741": "Samsung Galaxy Z Flip6",
    "SM-F731": "Samsung Galaxy Z Flip5",
    "SM-X710": "Samsung Galaxy Tab S9",
    "SM-X510": "Samsung Galaxy Tab S9 FE",
}


def _friendly_android_model(manu: str, model: str, market_name: str) -> str:
    m_clean = (model or "").strip()
    mkt = (market_name or "").strip()
    if mkt and len(mkt) >= 3:
        return mkt if manu.lower() in mkt.lower() else f"{manu} {mkt}".strip()
    up = m_clean.upper()
    for prefix, friendly in SAMSUNG_MODEL_PREFIXES.items():
        if up.startswith(prefix):
            return friendly
    if not m_clean:
        return "Android Device"
    return m_clean if manu.lower() in m_clean.lower() else f"{manu} {m_clean}".strip()


def _parse_battery(adb_bin: str, serial: str) -> Dict[str, str]:
    health_pct = "N/A"
    cycles = "N/A"
    samsung_usage_cycles: Optional[int] = None
    try:
        res = _run_cmd([adb_bin, "-s", serial, "shell", "dumpsys", "battery"], timeout=3.0)
        if res.returncode == 0:
            for line in res.stdout.splitlines():
                if ":" not in line:
                    continue
                k_raw, v_raw = line.split(":", 1)
                key = k_raw.strip().lower()
                val_str = v_raw.strip()
                if key == "level" and val_str.isdigit():
                    health_pct = f"{val_str}%"
                elif key in ("cycle count", "cycle_count", "charge_cycle") and val_str.isdigit():
                    c_int = int(val_str)
                    if 0 < c_int <= 9999:
                        cycles = str(c_int)
                elif key == "msavedbatteryusage" and val_str.isdigit():
                    # Samsung One UI stores 100 units per full 100% discharge cycle
                    c_est = int(val_str) // 100
                    if 0 < c_est <= 9999:
                        samsung_usage_cycles = c_est
        if cycles == "N/A" and samsung_usage_cycles is not None:
            cycles = str(samsung_usage_cycles)
    except Exception:
        pass
    return {"health": health_pct, "cycles": cycles}


def _check_android_locks(adb_bin: str, serial: str) -> Dict[str, str]:
    """
    Detect active Google Accounts (FRP risk) or MDM Device Owners.
    Legal policy: if locked/managed, block automated wipe and instruct owner unlock.
    """
    reasons: List[str] = []
    try:
        acc = _run_cmd([adb_bin, "-s", serial, "shell", "dumpsys", "account"], timeout=3.5)
        if acc.returncode == 0 and "type=com.google" in acc.stdout:
            reasons.append("Google Account Active (FRP)")
    except Exception:
        pass

    try:
        dpm = _run_cmd([adb_bin, "-s", serial, "shell", "dpm", "list-owners"], timeout=3.0)
        out = (dpm.stdout or "").strip()
        if dpm.returncode == 0 and out and "no device owner" not in out.lower():
            reasons.append("MDM Device Owner")
    except Exception:
        pass

    if reasons:
        return {"lock_status": "LOCKED", "lock_detail": " / ".join(reasons)}
    return {"lock_status": "CLEAR", "lock_detail": "Clear"}


def scan_android_devices(base_dir: Path) -> Dict[str, Any]:
    """Return discovered Android USB-C devices and tool availability."""
    adb_bin = find_platform_tool("adb", base_dir)
    fastboot_bin = find_platform_tool("fastboot", base_dir)
    devices: List[Dict[str, Any]] = []

    if adb_bin:
        try:
            # 8s timeout allows cold-start ADB server spawn on Windows Defender first run
            res = _run_cmd([adb_bin, "devices", "-l"], timeout=8.0)
            if res.returncode == 0:
                port_idx = 1
                for line in res.stdout.splitlines()[1:]:
                    line = line.strip()
                    if not line:
                        continue
                    parts = line.split()
                    serial = parts[0]
                    state = parts[1] if len(parts) > 1 else "unknown"

                    if state == "unauthorized":
                        devices.append(
                            {
                                "id": f"android-{serial}",
                                "port_label": f"PORT {port_idx:02d} • USB-C",
                                "platform": "android",
                                "make_model": "Android Device (Tap 'Allow' on Phone)",
                                "storage_gb": "N/A",
                                "os_version": "Android ADB",
                                "serial_number": serial,
                                "imei": "N/A",
                                "battery_health_pct": "N/A",
                                "battery_cycles": "N/A",
                                "encryption_state": "Awaiting ADB Auth",
                                "lock_status": "GUIDANCE",
                                "lock_detail": "Tap 'Allow USB Debugging' on phone screen",
                                "grade": "A",
                                "status": "UNAUTHORIZED",
                                "progress": 0,
                                "wipe_method": "ADB / Fastboot",
                                "operator_hint": "Unlock your phone screen and tap 'Always allow' -> 'Allow' on the USB Debugging popup. If the popup disappeared, unplug & replug the USB-C cable.",
                                "audit_id": None,
                                "sha256_hash": "",
                                "is_demo": False,
                            }
                        )
                        port_idx += 1
                        continue

                    if state != "device":
                        continue

                    manu = _adb_prop(adb_bin, serial, "ro.product.manufacturer").title()
                    model = _adb_prop(adb_bin, serial, "ro.product.model") or "Android Device"
                    market = _adb_prop(adb_bin, serial, "ro.product.marketname") or _adb_prop(
                        adb_bin, serial, "ro.config.marketing_name"
                    )
                    make_model = _friendly_android_model(manu, model, market)
                    os_ver = _adb_prop(adb_bin, serial, "ro.build.version.release") or "?"
                    crypto_state = _adb_prop(adb_bin, serial, "ro.crypto.state") or "unknown"
                    crypto_type = _adb_prop(adb_bin, serial, "ro.crypto.type") or ""
                    enc_label = (
                        f"{crypto_type.upper()} Active"
                        if crypto_state == "encrypted" and crypto_type
                        else ("Encrypted" if crypto_state == "encrypted" else crypto_state.title())
                    )
                    bat = _parse_battery(adb_bin, serial)
                    locks = _check_android_locks(adb_bin, serial)
                    storage = _parse_storage_gb(adb_bin, serial)
                    imei = _parse_imei(adb_bin, serial)

                    devices.append(
                        {
                            "id": f"android-{serial}",
                            "port_label": f"PORT {port_idx:02d} • USB-C",
                            "platform": "android",
                            "make_model": make_model,
                            "storage_gb": storage,
                            "os_version": f"Android {os_ver}",
                            "serial_number": serial,
                            "imei": imei,
                            "battery_health_pct": bat["health"],
                            "battery_cycles": bat["cycles"],
                            "encryption_state": enc_label,
                            "lock_status": locks["lock_status"],
                            "lock_detail": locks["lock_detail"],
                            "grade": "A",
                            "status": "LOCKED" if locks["lock_status"] == "LOCKED" else "READY",
                            "progress": 0,
                            "wipe_method": "Cryptographic Erase (Fastboot/Recovery)",
                            "audit_id": None,
                            "sha256_hash": "",
                            "is_demo": False,
                        }
                    )
                    port_idx += 1
        except Exception:
            pass

    if fastboot_bin:
        try:
            fb = _run_cmd([fastboot_bin, "devices"], timeout=3.0)
            if fb.returncode == 0:
                for line in fb.stdout.splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    serial = line.split()[0]
                    if any(d["serial_number"] == serial for d in devices):
                        continue
                    devices.append(
                        {
                            "id": f"android-fb-{serial}",
                            "port_label": f"FASTBOOT • USB-C",
                            "platform": "android",
                            "make_model": "Android Bootloader Device",
                            "storage_gb": "N/A",
                            "os_version": "Fastboot Mode",
                            "serial_number": serial,
                            "imei": "N/A",
                            "battery_health_pct": "N/A",
                            "battery_cycles": "N/A",
                            "encryption_state": "FBE",
                            "lock_status": "CLEAR",
                            "lock_detail": "Bootloader Ready",
                            "grade": "A",
                            "status": "READY",
                            "progress": 0,
                            "wipe_method": "fastboot -w (Cryptographic Erase)",
                            "audit_id": None,
                            "sha256_hash": "",
                            "is_demo": False,
                        }
                    )
        except Exception:
            pass

    return {
        "adb_found": bool(adb_bin),
        "fastboot_found": bool(fastboot_bin),
        "devices": devices,
    }


def wipe_android_device(
    base_dir: Path,
    serial: str,
    log_cb: Callable[[str], None],
) -> str:
    """
    Execute an authorised Android wipe using standard ADB/Fastboot recovery commands.
    Never performs FRP/Knox/MDM bypass.
    """
    adb_bin = find_platform_tool("adb", base_dir)
    fastboot_bin = find_platform_tool("fastboot", base_dir)

    if adb_bin:
        locks = _check_android_locks(adb_bin, serial)
        if locks["lock_status"] != "CLEAR":
            raise PermissionError(
                f"Wipe refused: {locks['lock_detail']}. Owner unlock required (No Bypass)."
            )

        log_cb(f"Android {serial}: triggering authorised recovery wipe...")
        res = _run_cmd(
            [adb_bin, "-s", serial, "shell", "cmd", "recovery", "--wipe_data"],
            timeout=10.0,
        )
        if res.returncode == 0:
            return "ADB Authorised Recovery Wipe"

        if fastboot_bin:
            log_cb(f"Android {serial}: rebooting into bootloader for fastboot -w...")
            _run_cmd([adb_bin, "-s", serial, "reboot", "bootloader"], timeout=6.0)
            fb_res = _run_cmd([fastboot_bin, "-s", serial, "-w"], timeout=30.0)
            if fb_res.returncode == 0:
                _run_cmd([fastboot_bin, "-s", serial, "reboot"], timeout=6.0)
                return "Fastboot Userdata Cryptographic Erase"

    if fastboot_bin:
        fb_res = _run_cmd([fastboot_bin, "-s", serial, "-w"], timeout=30.0)
        if fb_res.returncode == 0:
            _run_cmd([fastboot_bin, "-s", serial, "reboot"], timeout=6.0)
            return "Fastboot Userdata Cryptographic Erase"

    raise RuntimeError(
        "Unable to trigger Android wipe automatically. Ensure USB debugging or fastboot is authorised."
    )


def reboot_android_mode(base_dir: Path, serial: str, target_mode: str) -> str:
    """Reboot an authorised ADB device into recovery, bootloader (fastboot), or download mode."""
    if target_mode not in ("recovery", "bootloader", "download"):
        raise ValueError("Unsupported reboot target mode. Use recovery, bootloader, or download.")
    adb_bin = find_platform_tool("adb", base_dir)
    if not adb_bin:
        raise RuntimeError("adb binary not found. Run scripts/fetch_platform_tools.py first.")
    res = _run_cmd([adb_bin, "-s", serial, "reboot", target_mode], timeout=8.0)
    if res.returncode != 0:
        err = (res.stderr or res.stdout or "").strip()
        raise RuntimeError(f"adb reboot {target_mode} failed: {err or 'unknown error'}")
    return f"Rebooting {serial} into {target_mode} mode via ADB."
