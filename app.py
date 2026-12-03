#!/usr/bin/env python3
"""
SpecInfo PhoneWipe — Local Open-Source USB-C Phone Audit, Authorised Wipe & Zebra 50x25mm ZPL Server.
Zero external pip dependencies: runs purely on Python 3 standard library.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List
from urllib.parse import parse_qs, urlparse

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from core import __version__
from core.android_engine import reboot_android_mode, scan_android_devices, wipe_android_device
from core.db import Database
from core.demo_engine import DemoLabState
from core.ios_engine import scan_ios_devices, wipe_ios_device, wipe_ios_recovery_device
from core.reports import render_audit_report_html, render_batch_csv
from core.updater import check_github_release, get_local_adb_version, update_platform_tools_online
from core.usb_detector import scan_raw_usb_mobile_devices
from core.zebra_zpl import (
    build_label_data,
    generate_50x25_zpl,
    list_system_printers,
    print_zpl_payload,
)


def _setup_windowless_logging() -> None:
    """When launched via pythonw.exe on Windows, stdout/stderr are None; route to data/server.log."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    log_dir = BASE_DIR / "data"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_fh = open(log_dir / "server.log", "a", encoding="utf-8", buffering=1)
    if sys.stdout is None:
        sys.stdout = log_fh
    if sys.stderr is None:
        sys.stderr = log_fh


def _stop_idle_existing_instance(host: str, port: int) -> bool:
    """
    If an existing server is running on host:port:
    - Keep it untouched (return True = keep existing) ONLY if a wipe is actively in progress.
    - Otherwise send /api/shutdown so launching a newly updated folder always loads fresh code.
    """
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        req = urllib.request.Request(f"http://{host}:{port}/api/state", method="GET")
        with opener.open(req, timeout=0.8) as resp:
            if resp.status != 200:
                return False
            st = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return False

    if any(d.get("status") == "WIPING" for d in st.get("devices", [])):
        return True

    try:
        shut_req = urllib.request.Request(
            f"http://{host}:{port}/api/shutdown",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with opener.open(shut_req, timeout=1.0):
            pass
        for _ in range(12):
            time.sleep(0.15)
            try:
                with opener.open(
                    urllib.request.Request(f"http://{host}:{port}/api/state", method="GET"),
                    timeout=0.3,
                ):
                    continue
            except Exception:
                return False
    except Exception:
        return True
    return False


def open_ui_window(url: str, app_window: bool = False) -> None:
    """Open dashboard in frameless Edge/Chrome --app window on Windows, else default browser."""
    if app_window and os.name == "nt":
        candidates = [
            os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
            os.path.join(os.environ.get("ProgramFiles", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
            shutil.which("msedge") or "",
            os.path.join(os.environ.get("ProgramFiles", ""), "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Google", "Chrome", "Application", "chrome.exe"),
            shutil.which("chrome") or "",
        ]
        for exe in candidates:
            if exe and os.path.isfile(exe):
                try:
                    subprocess.Popen([exe, f"--app={url}", "--window-size=1380,880"])
                    return
                except Exception:
                    pass
    webbrowser.open(url)


class AppContext:
    """Shared runtime state across HTTP request threads."""

    def __init__(self, base_dir: Path, db_path: Path | None = None) -> None:
        self.base_dir = base_dir
        self.db = Database(db_path or (base_dir / "data" / "audit.db"))
        self.session_min_id = self.db.get_max_audit_id()
        self.demo = DemoLabState()
        self.demo.seed_initial_audit(self.db.ensure_demo_seed)
        self._log_lock = threading.Lock()
        self.logs: List[str] = []
        self.grades: Dict[str, str] = {}
        self.last_auto_sticker: Dict[str, Any] | None = None
        self.add_log(f"SpecInfo PhoneWipe v{__version__} initialised (Offline Zero-Cloud Mode).")

    def add_log(self, msg: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        line = f"[{ts}] {msg}"
        with self._log_lock:
            self.logs.append(line)
            if len(self.logs) > 80:
                self.logs = self.logs[-80:]

    def get_logs(self) -> List[str]:
        with self._log_lock:
            return list(self.logs[-12:])

    def collect_state(self) -> Dict[str, Any]:
        settings = self.db.get_settings()
        android_scan = scan_android_devices(self.base_dir)
        ios_scan = scan_ios_devices()

        devices: List[Dict[str, Any]] = []
        devices.extend(android_scan["devices"])
        devices.extend(ios_scan["devices"])
        devices.extend(scan_raw_usb_mobile_devices(devices))

        if settings["demo_mode"]:
            devices.extend(self.demo.list_devices())

        for d in devices:
            if d["id"] in self.grades:
                d["grade"] = self.grades[d["id"]]

        return {
            "version": __version__,
            "settings": settings,
            "tools": {
                "adb_found": android_scan["adb_found"],
                "adb_version": get_local_adb_version(self.base_dir) if android_scan["adb_found"] else "not installed",
                "fastboot_found": android_scan["fastboot_found"],
                "ios_tools_found": ios_scan["ios_tools_found"],
                "idevicerestore_found": ios_scan["idevicerestore_found"],
            },
            "devices": devices,
            "connected_count": len(devices),
            "wiped_total": self.db.count_wiped_total(),
            "logs": self.get_logs(),
            "last_auto_sticker": self.last_auto_sticker,
        }

    def find_device(self, device_id: str) -> Dict[str, Any] | None:
        state = self.collect_state()
        for dev in state["devices"]:
            if dev["id"] == device_id:
                return dev
        return None


def make_handler(ctx: AppContext):
    class SpecInfoHandler(BaseHTTPRequestHandler):
        server_version = f"SpecInfoPhoneWipe/{__version__}"

        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, code: int, payload: Dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_bytes(self, code: int, content_type: str, body: bytes, extra_headers: Dict[str, str] | None = None) -> None:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or 0)
            if length <= 0:
                return {}
            raw = self.rfile.read(length)
            return json.loads(raw.decode("utf-8"))

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path

            if path == "/api/state":
                self._send_json(HTTPStatus.OK, ctx.collect_state())
                return

            if path == "/api/printers":
                self._send_json(
                    HTTPStatus.OK,
                    {"printers": list_system_printers()},
                )
                return

            if path == "/api/settings":
                self._send_json(HTTPStatus.OK, {"settings": ctx.db.get_settings()})
                return

            if path == "/api/update/check":
                res = check_github_release()
                if res.get("update_available"):
                    ctx.add_log(f"Update check: {res.get('message')}")
                elif res.get("ok"):
                    ctx.add_log(f"Update check: {res.get('message')}")
                else:
                    ctx.add_log(f"Update check: {res.get('error', 'offline')}")
                self._send_json(HTTPStatus.OK, res)
                return

            if path == "/api/batches":
                settings = ctx.db.get_settings()
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "active_batch_id": settings["active_batch_id"],
                        "batches": ctx.db.list_batches(),
                    },
                )
                return

            if path == "/api/audit":
                qs = parse_qs(parsed.query)
                rows = ctx.db.query_audit_logs(
                    scope=qs.get("scope", ["all"])[0],
                    batch_id=qs.get("batch_id", [""])[0],
                    date_from=qs.get("date_from", [""])[0],
                    date_to=qs.get("date_to", [""])[0],
                    min_id=ctx.session_min_id,
                    exclude_demo=qs.get("exclude_demo", ["0"])[0].lower() in ("1", "true", "yes"),
                    only_wiped=qs.get("only_wiped", ["0"])[0].lower() in ("1", "true", "yes"),
                )
                self._send_json(
                    HTTPStatus.OK,
                    {"ok": True, "count": len(rows), "records": rows[:50]},
                )
                return

            if path == "/api/changelog":
                cl_path = BASE_DIR / "CHANGELOG.md"
                content = (
                    cl_path.read_text(encoding="utf-8", errors="ignore")
                    if cl_path.is_file()
                    else "# Changelog\nNo local CHANGELOG.md found."
                )
                self._send_json(HTTPStatus.OK, {"ok": True, "changelog": content})
                return

            if path == "/api/export/csv":
                qs = parse_qs(parsed.query)
                scope = qs.get("scope", ["all"])[0].strip().lower()
                batch_id = qs.get("batch_id", [""])[0].strip()
                date_from = qs.get("date_from", [""])[0].strip()
                date_to = qs.get("date_to", [""])[0].strip()
                exclude_demo = qs.get("exclude_demo", ["0"])[0].lower() in ("1", "true", "yes")
                only_wiped = qs.get("only_wiped", ["0"])[0].lower() in ("1", "true", "yes")

                rows = ctx.db.query_audit_logs(
                    scope=scope,
                    batch_id=batch_id,
                    date_from=date_from,
                    date_to=date_to,
                    min_id=ctx.session_min_id,
                    exclude_demo=exclude_demo,
                    only_wiped=only_wiped,
                )
                csv_data = render_batch_csv(rows)

                safe_slug = lambda s: re.sub(r"[^A-Za-z0-9._-]+", "-", s).strip("-") or "batch"
                if scope == "today":
                    fname = f"specinfo-phonewipe-today-{datetime.now(timezone.utc).strftime('%Y-%m-%d')}.csv"
                elif scope == "batch" and batch_id:
                    fname = f"specinfo-phonewipe-batch-{safe_slug(batch_id)}.csv"
                elif scope == "session":
                    fname = "specinfo-phonewipe-session.csv"
                elif scope == "date_range" and (date_from or date_to):
                    fname = f"specinfo-phonewipe-{safe_slug(date_from or 'start')}_to_{safe_slug(date_to or 'now')}.csv"
                else:
                    fname = "specinfo-phonewipe-audit-batch.csv"

                self._send_bytes(
                    HTTPStatus.OK,
                    "text/csv; charset=utf-8",
                    csv_data.encode("utf-8"),
                    {"Content-Disposition": f'attachment; filename="{fname}"'},
                )
                return

            if path.startswith("/api/report/"):
                try:
                    audit_id = int(path.rsplit("/", 1)[-1])
                except ValueError:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid audit ID"})
                    return
                record = ctx.db.get_audit_log(audit_id)
                if not record:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Audit record not found"})
                    return
                html_doc = render_audit_report_html(record)
                self._send_bytes(
                    HTTPStatus.OK, "text/html; charset=utf-8", html_doc.encode("utf-8")
                )
                return

            # Static asset serving
            rel = "index.html" if path == "/" else path.lstrip("/")
            if ".." in rel:
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "Forbidden"})
                return
            target = (STATIC_DIR / rel).resolve()
            if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.is_file():
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
                return

            mime, _ = mimetypes.guess_type(str(target))
            ctype = f"{mime or 'application/octet-stream'}; charset=utf-8"
            self._send_bytes(HTTPStatus.OK, ctype, target.read_bytes())

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            try:
                body = self._read_json()
            except Exception:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body"})
                return

            if path == "/api/settings":
                updated = ctx.db.update_settings(body)
                ctx.add_log(
                    f"Zebra settings saved (mode={updated['printer_mode']}, {updated['dpi']} DPI, auto_print={updated['auto_print_on_wipe']})."
                )
                self._send_json(HTTPStatus.OK, {"ok": True, "settings": updated})
                return

            if path == "/api/demo/toggle":
                cur = ctx.db.get_settings()
                new_val = not cur["demo_mode"]
                updated = ctx.db.update_settings({"demo_mode": new_val})
                ctx.add_log(f"Demo Lab mode {'enabled' if new_val else 'disabled'}.")
                self._send_json(HTTPStatus.OK, {"ok": True, "demo_mode": updated["demo_mode"]})
                return

            if path == "/api/demo/reset":
                ctx.demo.reset()
                ctx.demo.seed_initial_audit(ctx.db.ensure_demo_seed)
                ctx.last_auto_sticker = None
                ctx.add_log("Demo Lab USB-C hub slots reset to initial state.")
                self._send_json(HTTPStatus.OK, {"ok": True})
                return

            if path == "/api/demo/port05_mode":
                mode = str(body.get("mode") or "").strip()
                try:
                    updated = ctx.demo.set_demo_offline_state(mode)
                    ctx.add_log(
                        f"PORT 05 simulator -> {updated['make_model']} ({updated.get('usb_vid_pid', 'USB')})."
                    )
                    self._send_json(HTTPStatus.OK, {"ok": True, "device": updated})
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
                return

            if path == "/api/android/reboot":
                dev_id = str(body.get("device_id") or "")
                target_mode = str(body.get("mode") or "").strip().lower()
                dev = ctx.find_device(dev_id)
                if not dev or dev.get("platform") != "android":
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Android device not found."})
                    return
                if dev.get("is_demo"):
                    msg = f"Demo {dev['port_label']}: simulated ADB reboot -> {target_mode} mode."
                    ctx.add_log(msg)
                    self._send_json(HTTPStatus.OK, {"ok": True, "message": msg})
                    return
                try:
                    msg = reboot_android_mode(ctx.base_dir, dev["serial_number"], target_mode)
                    ctx.add_log(msg)
                    self._send_json(HTTPStatus.OK, {"ok": True, "message": msg})
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
                return

            if path == "/api/device/grade":
                dev_id = str(body.get("device_id") or "")
                grade = str(body.get("grade") or "").upper()
                if grade not in ("A", "B", "C"):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Grade must be A, B, or C."})
                    return
                ctx.grades[dev_id] = grade
                ctx.demo.set_grade(dev_id, grade)
                self._send_json(HTTPStatus.OK, {"ok": True, "device_id": dev_id, "grade": grade})
                return

            if path == "/api/zebra/preview":
                settings = ctx.db.get_settings()
                dev_id = str(body.get("device_id") or "")
                dev = ctx.find_device(dev_id) if dev_id else None
                if not dev:
                    dev = {
                        "make_model": "Samsung Galaxy S24",
                        "storage_gb": "256GB",
                        "imei": "354829104829104",
                        "serial_number": "SPEC50X25TEST",
                        "battery_health_pct": "96%",
                        "battery_cycles": "42",
                        "lock_status": "CLEAR",
                        "wipe_status": "WIPED & VERIFIED",
                        "grade": "A",
                        "sha256_hash": "a1b2c3d4e5f6",
                    }
                zpl = generate_50x25_zpl(
                    dev, dpi=settings["dpi"], operator_tag=settings["operator_tag"]
                )
                label_data = build_label_data(dev, operator_tag=settings["operator_tag"])
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "dpi": settings["dpi"],
                        "zpl": zpl,
                        "label": label_data,
                    },
                )
                return

            if path == "/api/zebra/print":
                settings = ctx.db.get_settings()
                dev_id = str(body.get("device_id") or "")
                dev = ctx.find_device(dev_id) if dev_id else None
                if not dev:
                    dev = {
                        "make_model": "Zebra 50x25mm Test",
                        "storage_gb": "256GB",
                        "imei": "354829104829104",
                        "serial_number": "TEST50X25MM",
                        "battery_health_pct": "100%",
                        "battery_cycles": "1",
                        "lock_status": "CLEAR",
                        "wipe_status": "WIPED & VERIFIED",
                        "grade": "A",
                        "sha256_hash": "test50x25ok",
                    }
                zpl = generate_50x25_zpl(
                    dev, dpi=settings["dpi"], operator_tag=settings["operator_tag"]
                )
                label_data = build_label_data(dev, operator_tag=settings["operator_tag"])
                try:
                    res = print_zpl_payload(zpl, settings)
                    if dev.get("audit_id"):
                        ctx.db.mark_zpl_printed(int(dev["audit_id"]))
                    ctx.add_log(f"Zebra 50x25mm: {res['message']}")
                    res["label"] = label_data
                    res["zpl"] = zpl
                    self._send_json(HTTPStatus.OK, res)
                except Exception as exc:
                    ctx.add_log(f"Zebra print warning: {exc}")
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"ok": False, "error": str(exc), "zpl": zpl, "label": label_data},
                    )
                return

            if path == "/api/wipe":
                dev_id = str(body.get("device_id") or "")
                dev = ctx.find_device(dev_id)
                if not dev:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": "Device not connected."})
                    return

                # Offline charging / guidance-only USB states (wait for Recovery/DFU/ADB)
                if dev.get("status") in ("OFFLINE / CHARGING", "GUIDANCE_NEEDED", "UNAUTHORIZED"):
                    self._send_json(
                        HTTPStatus.CONFLICT,
                        {
                            "ok": False,
                            "error": dev.get("operator_hint")
                            or "Device is powered off or awaiting Recovery/Fastboot/ADB mode.",
                        },
                    )
                    return

                # Hard legal boundary: refuse wipe on locked / managed devices (no bypass)
                if dev.get("lock_status") != "CLEAR":
                    ctx.db.insert_audit_log(
                        {**dev, "wipe_status": "BLOCKED_LOCKED", "wipe_method": "Refused (No Bypass)"}
                    )
                    ctx.add_log(
                        f"{dev['port_label']}: Wipe REFUSED — {dev.get('lock_detail')} (No Bypass)."
                    )
                    self._send_json(
                        HTTPStatus.FORBIDDEN,
                        {
                            "ok": False,
                            "error": "Owner Unlock Required (No Bypass). Device has active Find My / FRP / MDM lock.",
                        },
                    )
                    return

                settings = ctx.db.get_settings()

                def _finish_wipe(snapshot: Dict[str, Any]) -> None:
                    snapshot["wipe_status"] = "WIPED & VERIFIED"
                    rec = ctx.db.insert_audit_log(snapshot)
                    if snapshot.get("is_demo"):
                        ctx.demo.attach_audit(snapshot["id"], rec["id"], rec["sha256_hash"])
                    snapshot["audit_id"] = rec["id"]
                    snapshot["sha256_hash"] = rec["sha256_hash"]

                    cur_settings = ctx.db.get_settings()
                    if cur_settings["auto_print_on_wipe"]:
                        zpl = generate_50x25_zpl(
                            snapshot,
                            dpi=cur_settings["dpi"],
                            operator_tag=cur_settings["operator_tag"],
                        )
                        label_data = build_label_data(
                            snapshot, operator_tag=cur_settings["operator_tag"]
                        )
                        try:
                            p_res = print_zpl_payload(zpl, cur_settings)
                            ctx.db.mark_zpl_printed(rec["id"])
                            ctx.add_log(f"Auto-Print 50x25mm: {p_res['message']}")
                            ctx.last_auto_sticker = {
                                "device_id": snapshot["id"],
                                "audit_id": rec["id"],
                                "mode": p_res["mode"],
                                "label": label_data,
                                "zpl": zpl,
                                "ts": time.time(),
                            }
                        except Exception as exc:
                            ctx.add_log(f"Auto-Print 50x25mm failed ({exc}); ready for manual reprint.")
                            ctx.last_auto_sticker = {
                                "device_id": snapshot["id"],
                                "audit_id": rec["id"],
                                "mode": "browser_50x25",
                                "label": label_data,
                                "zpl": zpl,
                                "error": str(exc),
                                "ts": time.time(),
                            }

                if dev.get("is_demo"):
                    step_sleep = float(body.get("step_sleep", 0.7))
                    try:
                        ctx.demo.start_simulated_wipe(
                            dev_id,
                            step_sleep=step_sleep,
                            on_complete=_finish_wipe,
                            log_cb=ctx.add_log,
                        )
                        self._send_json(
                            HTTPStatus.ACCEPTED,
                            {"ok": True, "status": "WIPING", "device_id": dev_id},
                        )
                    except PermissionError as exc:
                        self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": str(exc)})
                    except Exception as exc:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
                    return

                # Real physical device wipe in background thread
                def _physical_worker() -> None:
                    try:
                        if dev.get("usb_mode") in ("ios_recovery", "ios_dfu"):
                            method = wipe_ios_recovery_device(dev.get("serial_number"), ctx.add_log)
                        elif dev["platform"] == "android":
                            method = wipe_android_device(
                                ctx.base_dir, dev["serial_number"], ctx.add_log
                            )
                        else:
                            method = wipe_ios_device(dev["udid"], ctx.add_log)
                        snap = dict(dev)
                        snap["wipe_method"] = method
                        _finish_wipe(snap)
                    except Exception as exc:
                        ctx.add_log(f"{dev['port_label']}: Wipe failed — {exc}")

                threading.Thread(target=_physical_worker, daemon=True).start()
                self._send_json(
                    HTTPStatus.ACCEPTED,
                    {"ok": True, "status": "WIPING", "device_id": dev_id},
                )
                return

            if path == "/api/shutdown":
                ctx.add_log("Shutdown requested from UI — stopping SpecInfo PhoneWipe server.")
                self._send_json(HTTPStatus.OK, {"ok": True, "message": "Server shutting down"})
                threading.Timer(0.2, self.server.shutdown).start()
                return

            if path == "/api/update/adb":
                try:
                    res = update_platform_tools_online(ctx.base_dir, ctx.add_log)
                    self._send_json(HTTPStatus.OK, res)
                except Exception as exc:
                    ctx.add_log(f"ADB updater failed: {exc}")
                    self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown API endpoint"})

    return SpecInfoHandler


def run_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    open_browser: bool = True,
    app_window: bool = False,
    force_demo: bool | None = None,
) -> None:
    _setup_windowless_logging()
    url = f"http://{host}:{port}"

    if _stop_idle_existing_instance(host, port):
        if open_browser:
            open_ui_window(url, app_window=app_window)
        return

    ctx = AppContext(BASE_DIR)
    if force_demo is not None:
        ctx.db.update_settings({"demo_mode": force_demo})

    server = ThreadingHTTPServer((host, port), make_handler(ctx))
    actual_port = server.server_address[1]
    url = f"http://{host}:{actual_port}"
    print(f"[SpecInfo PhoneWipe v{__version__}] Listening on {url}")
    print("[SpecInfo PhoneWipe] Press Ctrl+C to stop.")

    if open_browser:
        threading.Timer(0.5, lambda: open_ui_window(url, app_window=app_window)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[SpecInfo PhoneWipe] Shutting down cleanly.")
    finally:
        server.server_close()


def main() -> None:
    parser = argparse.ArgumentParser(description="SpecInfo PhoneWipe Local USB-C Workbench")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Bind port (default: 8765)")
    parser.add_argument("--no-browser", action="store_true", help="Do not open browser automatically")
    parser.add_argument(
        "--app-window",
        action="store_true",
        help="Open in native frameless Edge/Chrome --app window on Windows",
    )
    parser.add_argument("--demo", action="store_true", help="Force Demo Lab mode enabled on startup")
    args = parser.parse_args()

    run_server(
        host=args.host,
        port=args.port,
        open_browser=not args.no_browser,
        app_window=args.app_window,
        force_demo=True if args.demo else None,
    )


if __name__ == "__main__":
    main()
