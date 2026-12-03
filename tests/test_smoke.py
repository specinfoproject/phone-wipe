"""Automated smoke & integration tests for SpecInfo PhoneWipe MVP v1.0."""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from app import AppContext, make_handler
from core.ios_engine import APPLE_PRODUCT_MAP
from core.qr_svg import generate_qr_matrix, render_qr_svg
from core.updater import check_github_release, is_newer_version, parse_semver
from core.usb_detector import classify_usb_device, merge_usb_detections, parse_windows_pnp_entries
from core.zebra_zpl import build_label_data, generate_50x25_zpl


class SpecInfoPhoneWipeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_audit.db"
        self.ctx = AppContext(ROOT_DIR, db_path=self.db_path)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.ctx))
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def _req(self, path: str, method: str = "GET", body: dict | None = None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        req = urllib.request.Request(f"{self.base_url}{path}", data=data, headers=headers, method=method)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(req, timeout=5) as resp:
            return resp.status, resp.read().decode("utf-8")

    def test_zpl_50x25_203_and_300_dpi(self) -> None:
        dev = {
            "make_model": "Samsung Galaxy S24",
            "storage_gb": "256GB",
            "imei": "354829104829104",
            "serial_number": "R5CX109SPEC",
            "battery_health_pct": "96%",
            "battery_cycles": "42",
            "lock_status": "CLEAR",
            "wipe_status": "WIPED & VERIFIED",
            "grade": "A",
            "sha256_hash": "abcdef1234567890",
        }
        zpl_203 = generate_50x25_zpl(dev, dpi=203)
        self.assertIn("^PW400", zpl_203)
        self.assertIn("^LL200", zpl_203)
        self.assertIn("^BCN", zpl_203)
        self.assertIn("^BQN", zpl_203)
        self.assertIn("WIPED OK", zpl_203)

        zpl_300 = generate_50x25_zpl(dev, dpi=300)
        self.assertIn("^PW600", zpl_300)
        self.assertIn("^LL300", zpl_300)

    def test_http_endpoints_and_locked_refusal(self) -> None:
        code, html_body = self._req("/")
        self.assertEqual(code, 200)
        self.assertIn("SpecInfo PhoneWipe", html_body)
        self.assertIn("btn-quit-app", html_body)

        code, state_raw = self._req("/api/state")
        self.assertEqual(code, 200)
        state = json.loads(state_raw)
        self.assertGreaterEqual(len(state["devices"]), 4)

        code, printers_raw = self._req("/api/printers")
        self.assertEqual(code, 200)
        self.assertIn("printers", json.loads(printers_raw))

        code, prev_raw = self._req("/api/zebra/preview", method="POST", body={"device_id": "demo-port-01"})
        self.assertEqual(code, 200)
        prev = json.loads(prev_raw)
        self.assertIn("^PW400", prev["zpl"])
        self.assertIn("^BQN,2,3^FDMA,", prev["zpl"])
        self.assertEqual(prev["label"]["badge"], "WIPED OK")
        self.assertIn("<svg viewBox=", prev["label"]["qr_svg"])
        self.assertEqual(len(prev["label"]["qr_rows"]), 29)

        # Optical QR decode verification if OpenCV or zbarimg + PIL is installed in test env
        try:
            import cv2  # type: ignore
            import numpy as np  # type: ignore

            mat = generate_qr_matrix(prev["label"]["qr_payload"])
            qz = 4
            n = len(mat) + qz * 2
            img = np.full((n * 8, n * 8), 255, dtype=np.uint8)
            for r, row in enumerate(mat):
                for c, v in enumerate(row):
                    if v:
                        y0, x0 = (r + qz) * 8, (c + qz) * 8
                        img[y0 : y0 + 8, x0 : x0 + 8] = 0
            decoded, _, _ = cv2.QRCodeDetector().detectAndDecode(img)
            self.assertEqual(decoded, prev["label"]["qr_payload"])
        except ImportError:
            pass

        # Locked device (PORT 04) MUST be refused with HTTP 403 (No Bypass)
        with self.assertRaises(urllib.error.HTTPError) as err_ctx:
            self._req("/api/wipe", method="POST", body={"device_id": "demo-port-04"})
        self.assertEqual(err_ctx.exception.code, 403)
        err_ctx.exception.close()

    def test_demo_wipe_audit_report_and_csv(self) -> None:
        # Force browser_50x25 mode so auto-print succeeds cleanly in headless tests
        self._req("/api/settings", method="POST", body={"printer_mode": "browser_50x25", "auto_print_on_wipe": True})

        code, res_raw = self._req(
            "/api/wipe",
            method="POST",
            body={"device_id": "demo-port-03", "step_sleep": 0.05},
        )
        self.assertEqual(code, 202)
        self.assertTrue(json.loads(res_raw)["ok"])

        # Wait up to 2s for background simulated wipe to finish
        audit_id = None
        for _ in range(25):
            time.sleep(0.08)
            _, st_raw = self._req("/api/state")
            st = json.loads(st_raw)
            d3 = next(d for d in st["devices"] if d["id"] == "demo-port-03")
            if d3["status"] == "WIPED & VERIFIED":
                audit_id = d3["audit_id"]
                break

        self.assertIsNotNone(audit_id)
        code, report_html = self._req(f"/api/report/{audit_id}")
        self.assertEqual(code, 200)
        self.assertIn("Google Pixel 8", report_html)
        self.assertIn("SHA-256 Canonical Audit Digest", report_html)

        code, csv_text = self._req("/api/export/csv")
        self.assertEqual(code, 200)
        self.assertIn("sha256_hash", csv_text)
        self.assertIn("Google Pixel 8", csv_text)

    def test_usb_vid_pid_classification_and_deduplication(self) -> None:
        rec = classify_usb_device("05ac", "1281", serial="ECID001")
        self.assertIsNotNone(rec)
        self.assertEqual(rec["status"], "RECOVERY_READY")
        self.assertEqual(rec["usb_mode"], "ios_recovery")

        dfu = classify_usb_device("05ac", "1227", serial="DFU001")
        self.assertEqual(dfu["usb_mode"], "ios_dfu")

        odin = classify_usb_device("04e8", "685d", serial="SAM001")
        self.assertEqual(odin["status"], "GUIDANCE_NEEDED")
        self.assertEqual(odin["usb_mode"], "samsung_download")

        fb = classify_usb_device("18d1", "4ee0", serial="PIX001")
        self.assertEqual(fb["usb_mode"], "android_fastboot")

        # Windows composite interfaces MI_00 & MI_01 (including 6&... bus IDs) must collapse to 1 entry
        pnp_rows = [
            {"Name": "USB Composite Device", "PNPDeviceID": r"USB\VID_04E8&PID_6863\RZCW307FHVE", "ConfigManagerErrorCode": 0},
            {"Name": "Remote NDIS based Internet Sharing Device", "PNPDeviceID": r"USB\VID_04E8&PID_6863&MI_00\6&1A2B3C&0&0000", "ConfigManagerErrorCode": 0},
            {"Name": "ADB Interface", "PNPDeviceID": r"USB\VID_04E8&PID_6863&MI_01\6&1A2B3C&0&0001", "ConfigManagerErrorCode": 28},
        ]
        parsed = parse_windows_pnp_entries(pnp_rows)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0][2], "RZCW307FHVE")
        self.assertTrue(parsed[0][5])  # driver_missing=True from Code 28

        rndis_cards = merge_usb_detections([], parsed)
        self.assertEqual(len(rndis_cards), 1)
        self.assertEqual(rndis_cards[0]["usb_mode"], "samsung_rndis")
        self.assertIn("Tethering", rndis_cards[0]["make_model"])

        # Deduplicate against an already active ADB device with the same serial
        active_adb = [{"platform": "android", "serial_number": "RZCW307FHVE", "is_demo": False}]
        merged = merge_usb_detections(active_adb, parsed)
        self.assertEqual(len(merged), 0)

    def test_demo_port05_offline_to_ios_recovery_wipe_and_reboot(self) -> None:
        self._req("/api/settings", method="POST", body={"printer_mode": "browser_50x25", "auto_print_on_wipe": True})

        # By default PORT 05 is OFFLINE / CHARGING -> wipe must return 409 Conflict with guidance
        with self.assertRaises(urllib.error.HTTPError) as err_ctx:
            self._req("/api/wipe", method="POST", body={"device_id": "demo-port-05"})
        self.assertEqual(err_ctx.exception.code, 409)
        err_ctx.exception.close()

        # Switch PORT 05 simulator to iOS Recovery Mode (05ac:1281) and wipe without screen PIN
        code, sw_raw = self._req("/api/demo/port05_mode", method="POST", body={"mode": "ios_recovery"})
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(sw_raw)["device"]["status"], "RECOVERY_READY")

        code, wipe_raw = self._req(
            "/api/wipe",
            method="POST",
            body={"device_id": "demo-port-05", "step_sleep": 0.04},
        )
        self.assertEqual(code, 202)
        self.assertTrue(json.loads(wipe_raw)["ok"])

        audit_id = None
        for _ in range(25):
            time.sleep(0.06)
            _, st_raw = self._req("/api/state")
            st = json.loads(st_raw)
            d5 = next(d for d in st["devices"] if d["id"] == "demo-port-05")
            if d5["status"] == "WIPED & VERIFIED":
                audit_id = d5["audit_id"]
                break

        self.assertIsNotNone(audit_id)

        # Test ADB reboot endpoint in demo mode
        code, reb_raw = self._req(
            "/api/android/reboot",
            method="POST",
            body={"device_id": "demo-port-03", "mode": "recovery"},
        )
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(reb_raw)["ok"])

    def test_shutdown_endpoint_stops_server_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp2:
            ctx2 = AppContext(ROOT_DIR, db_path=Path(tmp2) / "shutdown_test.db")
            srv2 = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(ctx2))
            port2 = srv2.server_address[1]
            t2 = threading.Thread(target=srv2.serve_forever, daemon=True)
            t2.start()
            try:
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port2}/api/shutdown",
                    data=b"{}",
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with opener.open(req, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertTrue(json.loads(resp.read().decode("utf-8"))["ok"])
                t2.join(timeout=2.5)
                self.assertFalse(t2.is_alive())
            finally:
                srv2.server_close()

    def test_github_release_updater(self) -> None:
        self.assertEqual(parse_semver("v1.1.0"), (1, 1, 0))
        self.assertEqual(parse_semver("1.2.3-beta"), (1, 2, 3))
        self.assertTrue(is_newer_version("1.1.0", "v1.2.0"))
        self.assertFalse(is_newer_version("1.1.0", "v1.1.0"))
        self.assertFalse(is_newer_version("1.2.0", "v1.1.9"))

        code, html_body = self._req("/")
        self.assertEqual(code, 200)
        self.assertIn("btn-check-updates", html_body)

        # Mock local GitHub Releases server (200 with v1.2.0 ZIP + 404 no releases yet)
        from http.server import BaseHTTPRequestHandler as _BH

        class _MockGH(_BH):
            def log_message(self, *args):
                return

            def do_GET(self):
                if self.path == "/latest-ok":
                    body = json.dumps(
                        {
                            "tag_name": "v1.2.0",
                            "published_at": "2026-12-15T12:00:00Z",
                            "html_url": "https://github.com/specinfoproject/phone-wipe/releases/tag/v1.2.0",
                            "body": "- Added Zebra templates\n- Improved iOS DFU",
                            "assets": [
                                {
                                    "name": "SpecInfo-PhoneWipe-Windows-Portable-v1.2.zip",
                                    "size": 20971520,
                                    "browser_download_url": "https://github.com/specinfoproject/phone-wipe/releases/download/v1.2.0/SpecInfo-PhoneWipe-Windows-Portable-v1.2.zip",
                                }
                            ],
                        }
                    ).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_response(404)
                    self.end_headers()

        gh_srv = ThreadingHTTPServer(("127.0.0.1", 0), _MockGH)
        gh_port = gh_srv.server_address[1]
        gh_t = threading.Thread(target=gh_srv.serve_forever, daemon=True)
        gh_t.start()
        no_proxy = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            res_new = check_github_release(
                current_ver="1.1.0",
                api_url=f"http://127.0.0.1:{gh_port}/latest-ok",
                opener=no_proxy,
            )
            self.assertTrue(res_new["ok"])
            self.assertTrue(res_new["update_available"])
            self.assertEqual(res_new["latest_version"], "1.2.0")
            self.assertEqual(res_new["asset_name"], "SpecInfo-PhoneWipe-Windows-Portable-v1.2.zip")

            res_same = check_github_release(
                current_ver="1.2.0",
                api_url=f"http://127.0.0.1:{gh_port}/latest-ok",
                opener=no_proxy,
            )
            self.assertTrue(res_same["ok"])
            self.assertFalse(res_same["update_available"])

            res_404 = check_github_release(
                current_ver="1.1.0",
                api_url=f"http://127.0.0.1:{gh_port}/no-release",
                opener=no_proxy,
            )
            self.assertTrue(res_404["ok"])
            self.assertEqual(res_404["status"], "no_releases_yet")
        finally:
            gh_srv.shutdown()
            gh_srv.server_close()

    def test_changelog_and_ipad_tablet_support(self) -> None:
        # iPad marketing model mapping + Wi-Fi tablet SN fallback on Zebra 50x25mm sticker
        self.assertEqual(APPLE_PRODUCT_MAP["iPad13,18"], "iPad (10th Gen USB-C)")
        self.assertIn("M4", APPLE_PRODUCT_MAP["iPad16,3"])

        wifi_tablet_lbl = build_label_data(
            {
                "make_model": "iPad (10th Gen USB-C)",
                "storage_gb": "64GB",
                "serial_number": "DLXIPAD10WIFI",
                "imei": "N/A",
                "battery_health_pct": "97%",
                "battery_cycles": "28",
                "lock_status": "CLEAR",
                "wipe_status": "WIPED & VERIFIED",
                "grade": "A",
            }
        )
        self.assertEqual(wifi_tablet_lbl["id_label"], "SN")
        self.assertEqual(wifi_tablet_lbl["primary_id"], "DLXIPAD10WIFI")

        lenovo_tab = classify_usb_device("17ef", "7890", serial="LENOVOTAB01")
        self.assertIsNotNone(lenovo_tab)
        self.assertIn("Lenovo", lenovo_tab["make_model"])

        code, cl_raw = self._req("/api/changelog")
        self.assertEqual(code, 200)
        cl_json = json.loads(cl_raw)
        self.assertTrue(cl_json["ok"])
        self.assertIn("## [1.1.0]", cl_json["changelog"])
        self.assertIn("## [Unreleased]", cl_json["changelog"])

    def test_batch_csv_filtering_and_db_migration(self) -> None:
        # 1. Switch active batch to PALETA-04 and wipe demo-port-02 (iPhone 15 Pro)
        self._req(
            "/api/settings",
            method="POST",
            body={"printer_mode": "browser_50x25", "active_batch_id": "PALETA-04"},
        )
        code, _ = self._req(
            "/api/wipe",
            method="POST",
            body={"device_id": "demo-port-02", "step_sleep": 0.04},
        )
        self.assertEqual(code, 202)
        for _ in range(25):
            time.sleep(0.06)
            _, st_raw = self._req("/api/state")
            d2 = next(d for d in json.loads(st_raw)["devices"] if d["id"] == "demo-port-02")
            if d2["status"] == "WIPED & VERIFIED":
                break

        # Insert a simulated physical non-demo record + a BLOCKED_LOCKED record
        self.ctx.db.insert_audit_log(
            {
                "make_model": "Google Pixel 9 Pro",
                "storage_gb": "256GB",
                "serial_number": "REALUSB999",
                "imei": "351111222233334",
                "wipe_status": "WIPED & VERIFIED",
                "batch_id": "PALETA-04",
                "is_demo": False,
            }
        )
        self.ctx.db.insert_audit_log(
            {
                "make_model": "Locked iPhone 15",
                "serial_number": "LOCKED999",
                "wipe_status": "BLOCKED_LOCKED",
                "batch_id": "PALETA-04",
                "is_demo": False,
            }
        )

        # Verify /api/batches lists both BATCH-01 and PALETA-04
        code, b_raw = self._req("/api/batches")
        self.assertEqual(code, 200)
        b_names = [b["batch_id"] for b in json.loads(b_raw)["batches"]]
        self.assertIn("BATCH-01", b_names)
        self.assertIn("PALETA-04", b_names)

        # Export CSV filtered strictly to PALETA-04 + exclude_demo=1 + only_wiped=1
        code, csv_paleta = self._req(
            "/api/export/csv?scope=batch&batch_id=PALETA-04&exclude_demo=1&only_wiped=1"
        )
        self.assertEqual(code, 200)
        self.assertIn("Google Pixel 9 Pro", csv_paleta)
        self.assertNotIn("iPhone 15 Pro", csv_paleta)       # excluded because is_demo=1
        self.assertNotIn("Locked iPhone 15", csv_paleta)    # excluded because BLOCKED_LOCKED
        self.assertNotIn("Samsung Galaxy S24", csv_paleta)  # excluded because BATCH-01

        # Today scope returns today's records
        code, csv_today = self._req("/api/export/csv?scope=today")
        self.assertEqual(code, 200)
        self.assertIn("Google Pixel 9 Pro", csv_today)
        self.assertIn("iPhone 15 Pro", csv_today)


if __name__ == "__main__":
    unittest.main()
