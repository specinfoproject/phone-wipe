"""Native Zebra 50x25mm (5x2.5cm) ZPL generator and cross-platform RAW print engine."""

from __future__ import annotations

import ctypes
import glob
import os
import re
import socket
import subprocess
from datetime import datetime, timezone
from typing import Any, Dict, List

from core.qr_svg import generate_qr_rows, render_qr_svg


def _sanitize_zpl_text(value: Any, max_len: int = 40) -> str:
    """Strip ZPL control chars (^, ~) and non-printable bytes."""
    text = str(value or "").replace("^", " ").replace("~", " ").strip()
    text = re.sub(r"[\r\n\t]+", " ", text)
    return text[:max_len]


def _scale(val: int, dpi: int) -> int:
    """Scale 203 DPI coordinates (8 dpmm) to 300 DPI (12 dpmm) cleanly."""
    if int(dpi) == 300:
        return int(round(val * 1.5))
    return int(val)


def build_label_data(device: Dict[str, Any], operator_tag: str = "SPECINFO") -> Dict[str, Any]:
    """Normalize device fields for both ZPL generation and 1:1 browser preview."""
    model = _sanitize_zpl_text(device.get("make_model") or "Mobile Device", 24)
    storage = _sanitize_zpl_text(device.get("storage_gb") or "", 8)
    title = f"{model} {storage}".strip() if storage and storage not in model else model
    title = title[:28]

    imei = _sanitize_zpl_text(device.get("imei") or "", 20)
    serial = _sanitize_zpl_text(device.get("serial_number") or "UNKNOWN", 20)
    primary_id = imei if imei and imei != "N/A" else serial

    bat_pct = _sanitize_zpl_text(device.get("battery_health_pct") or "N/A", 8)
    if bat_pct != "N/A" and "%" not in bat_pct:
        bat_pct = f"{bat_pct}%"
    cycles = _sanitize_zpl_text(device.get("battery_cycles") or "", 8)
    bat_line = f"BAT: {bat_pct} ({cycles}c)" if cycles and cycles != "N/A" else f"BAT: {bat_pct}"

    lock_status = _sanitize_zpl_text(device.get("lock_status") or "CLEAR", 12).upper()
    raw_status = _sanitize_zpl_text(
        device.get("wipe_status") or device.get("status") or "AUDITED", 24
    ).upper()
    badge = (
        "WIPED OK"
        if "WIPED" in raw_status
        else ("LOCKED" if ("LOCK" in lock_status or "LOCK" in raw_status) else "AUDIT OK")
    )

    grade = _sanitize_zpl_text(device.get("grade") or "A", 4).upper()
    ts = _sanitize_zpl_text(
        device.get("timestamp_utc")
        or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
        16,
    )
    sha = _sanitize_zpl_text(device.get("sha256_hash") or "SHA-OK", 12)
    op = _sanitize_zpl_text(operator_tag or "SPECINFO", 10)
    # Compact uppercase QR payload (<= 52 chars -> crisp 29x29 QR matrix for instant phone scan)
    qr_payload = (
        f"{op.upper()}/{primary_id.upper()}/{badge}/B:{bat_pct.upper()}/G:{grade}/{sha[:6].upper()}"
    )

    return {
        "title": title,
        "badge": badge,
        "primary_id": primary_id,
        "id_label": "IMEI" if (imei and imei != "N/A") else "SN",
        "serial": serial,
        "imei": imei or "N/A",
        "bat_line": bat_line,
        "lock_status": lock_status,
        "grade": grade,
        "timestamp": ts,
        "sha_short": sha[:10],
        "operator": op,
        "qr_payload": qr_payload,
        "qr_svg": render_qr_svg(qr_payload, quiet_zone=4),
        "qr_rows": generate_qr_rows(qr_payload),
    }


def generate_50x25_zpl(
    device: Dict[str, Any], dpi: int = 203, operator_tag: str = "SPECINFO"
) -> str:
    """
    Generate raw ZPL for a standard 50x25mm (5x2.5cm) smartphone back sticker.
    - 203 DPI (8 dots/mm): 400 x 200 dots
    - 300 DPI (12 dots/mm): 600 x 300 dots
    """
    dpi_val = 300 if int(dpi) == 300 else 203
    d = build_label_data(device, operator_tag=operator_tag)

    pw = _scale(400, dpi_val)
    ll = _scale(200, dpi_val)
    s = lambda v: _scale(v, dpi_val)

    # Code 128 module width: 1 dot at 203 DPI fits long 15-digit IMEIs inside 250 dots;
    # 2 dots at 300 DPI keeps crisp barcode scanning.
    by_width = 2 if dpi_val == 300 else 1
    # Larger QR module magnification (3 dots @ 203 DPI / 4 dots @ 300 DPI) + Level M
    # with clean >4-module white quiet zone on all 4 sides for instant phone scanning.
    qr_mag = 4 if dpi_val == 300 else 3

    lines = [
        "^XA",
        "^CI28",
        f"^PW{pw}",
        f"^LL{ll}",
        "^LH0,0",
        "^LS0",
        # Outer subtle top divider
        f"^FO{s(10)},{s(38)}^GB{s(380)},{s(2)},{s(2)}^FS",
        # Model + Storage Title
        f"^FO{s(10)},{s(10)}^A0N,{s(22)},{s(20)}^FB{s(276)},1,0,L^FD{d['title']}^FS",
        # Inverted status badge (WIPED OK / AUDIT OK)
        f"^FO{s(292)},{s(8)}^GB{s(98)},{s(26)},{s(26)}^FS",
        f"^FO{s(292)},{s(13)}^FR^A0N,{s(18)},{s(16)}^FB{s(98)},1,0,C^FD{d['badge']}^FS",
        # Code 128 Barcode (left column)
        f"^FO{s(12)},{s(48)}^BY{by_width},2,{s(48)}^BCN,{s(48)},N,N,N^FD{d['primary_id']}^FS",
        # Human-readable IMEI/SN below barcode
        f"^FO{s(12)},{s(102)}^A0N,{s(18)},{s(16)}^FB{s(256)},1,0,L^FD{d['id_label']}: {d['primary_id']}^FS",
        # Scannable ISO QR Code (right column with wide white quiet zone, zero border)
        f"^FO{s(290)},{s(50)}^BQN,2,{qr_mag}^FDMA,{d['qr_payload']}^FS",
        # Bottom divider (strictly inside left column so QR quiet zone stays untouched)
        f"^FO{s(10)},{s(126)}^GB{s(258)},{s(1)},{s(1)}^FS",
        # Battery & Lock status
        f"^FO{s(12)},{s(135)}^A0N,{s(18)},{s(15)}^FB{s(256)},1,0,L^FD{d['bat_line']}  LOCK:{d['lock_status']}^FS",
        # Timestamp + Grade + Operator
        f"^FO{s(12)},{s(162)}^A0N,{s(16)},{s(14)}^FB{s(256)},1,0,L^FD{d['timestamp']}  GRD:{d['grade']}  {d['operator']}^FS",
        "^XZ",
    ]
    return "\n".join(lines) + "\n"


def list_system_printers() -> List[Dict[str, str]]:
    """Detect installed printers on Windows (PowerShell/WMIC) or Linux (USB lp / CUPS)."""
    printers: List[Dict[str, str]] = []
    if os.name == "nt":
        seen = set()
        no_win = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            proc = subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "Get-Printer | Select-Object -ExpandProperty Name",
                ],
                capture_output=True,
                text=True,
                timeout=4,
                creationflags=no_win,
            )
            if proc.returncode == 0:
                for line in proc.stdout.splitlines():
                    name = line.strip()
                    if name and name not in seen:
                        seen.add(name)
                        printers.append({"name": name, "mode": "windows_raw"})
        except Exception:
            pass

        if not printers:
            try:
                proc = subprocess.run(
                    ["wmic", "printer", "get", "name"],
                    capture_output=True,
                    text=True,
                    timeout=4,
                    creationflags=no_win,
                )
                if proc.returncode == 0:
                    for line in proc.stdout.splitlines()[1:]:
                        name = line.strip()
                        if name and name not in seen:
                            seen.add(name)
                            printers.append({"name": name, "mode": "windows_raw"})
            except Exception:
                pass
    else:
        for dev in sorted(glob.glob("/dev/usb/lp*")):
            printers.append({"name": dev, "mode": "linux_usb_cups"})
        try:
            proc = subprocess.run(
                ["lpstat", "-a"],
                capture_output=True,
                text=True,
                timeout=3,
            )
            if proc.returncode == 0:
                for line in proc.stdout.splitlines():
                    queue = line.split()[0].strip() if line.strip() else ""
                    if queue:
                        printers.append({"name": queue, "mode": "linux_usb_cups"})
        except Exception:
            pass

    return printers


def _send_windows_raw(printer_name: str, zpl_bytes: bytes) -> None:
    """Send raw ZPL bytes directly to Windows Print Spooler using ctypes winspool."""
    if os.name != "nt":
        raise RuntimeError("Windows RAW spooler is only available on Windows.")
    if not printer_name:
        raise ValueError("No Windows Zebra printer selected in settings.")

    class DOC_INFO_1W(ctypes.Structure):
        _fields_ = [
            ("pDocName", ctypes.c_wchar_p),
            ("pOutputFile", ctypes.c_wchar_p),
            ("pDatatype", ctypes.c_wchar_p),
        ]

    winspool = ctypes.WinDLL("winspool.drv", use_last_error=True)
    handle = ctypes.c_void_p()

    if not winspool.OpenPrinterW(ctypes.c_wchar_p(printer_name), ctypes.byref(handle), None):
        err = ctypes.get_last_error()
        raise RuntimeError(f"OpenPrinterW failed for '{printer_name}' (WinError {err}).")

    try:
        doc_info = DOC_INFO_1W(
            pDocName="SpecInfo PhoneWipe 50x25mm ZPL",
            pOutputFile=None,
            pDatatype="RAW",
        )
        job_id = winspool.StartDocPrinterW(handle, 1, ctypes.byref(doc_info))
        if job_id == 0:
            err = ctypes.get_last_error()
            raise RuntimeError(f"StartDocPrinterW failed (WinError {err}).")
        try:
            if not winspool.StartPagePrinter(handle):
                err = ctypes.get_last_error()
                raise RuntimeError(f"StartPagePrinter failed (WinError {err}).")
            try:
                written = ctypes.c_ulong(0)
                buf = ctypes.create_string_buffer(zpl_bytes)
                if not winspool.WritePrinter(handle, buf, len(zpl_bytes), ctypes.byref(written)):
                    err = ctypes.get_last_error()
                    raise RuntimeError(f"WritePrinter failed (WinError {err}).")
            finally:
                winspool.EndPagePrinter(handle)
        finally:
            winspool.EndDocPrinter(handle)
    finally:
        winspool.ClosePrinter(handle)


def _send_tcp_raw(host: str, port: int, zpl_bytes: bytes, timeout: float = 4.0) -> None:
    if not host:
        raise ValueError("Printer IP / hostname is required for TCP RAW mode.")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout)
        sock.connect((host, int(port)))
        sock.sendall(zpl_bytes)


def _send_linux_usb_or_cups(target: str, zpl_bytes: bytes) -> None:
    if not target:
        raise ValueError("Linux USB device path or CUPS queue name is required.")
    if target.startswith("/dev/"):
        if not os.path.exists(target):
            raise FileNotFoundError(f"Device node '{target}' not found.")
        with open(target, "wb") as fh:
            fh.write(zpl_bytes)
    else:
        proc = subprocess.run(
            ["lp", "-d", target, "-o", "raw"],
            input=zpl_bytes,
            capture_output=True,
            timeout=6,
        )
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", errors="ignore").strip()
            raise RuntimeError(f"CUPS lp failed: {err or 'unknown error'}")


def print_zpl_payload(zpl_str: str, settings: Dict[str, Any]) -> Dict[str, Any]:
    """Dispatch raw ZPL according to saved Zebra printer settings."""
    mode = str(settings.get("printer_mode") or "browser_50x25")
    zpl_bytes = zpl_str.encode("utf-8")

    if mode == "browser_50x25":
        return {
            "ok": True,
            "mode": "browser_50x25",
            "message": "50x25mm sticker rendered in browser preview/print mode.",
            "zpl": zpl_str,
        }

    if mode == "windows_raw":
        printer_name = str(settings.get("windows_printer_name") or "").strip()
        _send_windows_raw(printer_name, zpl_bytes)
        return {
            "ok": True,
            "mode": "windows_raw",
            "message": f"Sent 50x25mm RAW ZPL to '{printer_name}'.",
        }

    if mode == "tcp_raw":
        host = str(settings.get("tcp_host") or "").strip()
        port = int(settings.get("tcp_port") or 9100)
        _send_tcp_raw(host, port, zpl_bytes)
        return {
            "ok": True,
            "mode": "tcp_raw",
            "message": f"Sent 50x25mm RAW ZPL to {host}:{port}.",
        }

    if mode == "linux_usb_cups":
        target = str(settings.get("linux_device_or_queue") or "/dev/usb/lp0").strip()
        _send_linux_usb_or_cups(target, zpl_bytes)
        return {
            "ok": True,
            "mode": "linux_usb_cups",
            "message": f"Sent 50x25mm RAW ZPL to '{target}'.",
        }

    raise ValueError(f"Unsupported printer mode: {mode}")
