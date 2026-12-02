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


def _parse_battery(adb_bin: str, serial: str) -> Dict[str, str]:
    health_pct = "N/A"
    cycles = "N/A"
    try:
        res = _run_cmd([adb_bin, "-s", serial, "shell", "dumpsys", "battery"], timeout=3.0)
        if res.returncode == 0:
            for line in res.stdout.splitlines():
                low = line.strip().lower()
                if low.startswith("level:"):
                    health_pct = f"{line.split(':', 1)[1].strip()}%"
                elif "cycle" in low and ":" in low:
                    val = re.sub(r"[^0-9]", "", line.split(":", 1)[1])
                    if val:
                        cycles = val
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
            res = _run_cmd([adb_bin, "devices", "-l"], timeout=4.0)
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
                                "make_model": "Android Device (ADB Unauthorized)",
                                "storage_gb": "N/A",
                                "os_version": "Android",
                                "serial_number": serial,
                                "imei": "N/A",
                                "battery_health_pct": "N/A",
                                "battery_cycles": "N/A",
                                "encryption_state": "Unknown",
                                "lock_status": "LOCKED",
                                "lock_detail": "Tap 'Allow USB Debugging' on phone screen",
                                "grade": "A",
                                "status": "UNAUTHORIZED",
                                "progress": 0,
                                "wipe_method": "ADB / Fastboot",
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
                    make_model = model if manu.lower() in model.lower() else f"{manu} {model}".strip()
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

                    devices.append(
                        {
                            "id": f"android-{serial}",
                            "port_label": f"PORT {port_idx:02d} • USB-C",
                            "platform": "android",
                            "make_model": make_model,
                            "storage_gb": storage,
                            "os_version": f"Android {os_ver}",
                            "serial_number": serial,
                            "imei": "N/A",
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
