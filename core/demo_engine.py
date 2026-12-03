"""Interactive Demo Lab engine so users can test wiping & Zebra 50x25mm stickers offline."""

from __future__ import annotations

import copy
import threading
import time
from typing import Any, Callable, Dict, List

INITIAL_DEMO_DEVICES: List[Dict[str, Any]] = [
    {
        "id": "demo-port-01",
        "port_label": "PORT 01 • USB-C",
        "platform": "android",
        "make_model": "Samsung Galaxy S24",
        "storage_gb": "256GB",
        "os_version": "Android 15",
        "serial_number": "R5CX109SPEC",
        "imei": "354829104829104",
        "battery_health_pct": "96%",
        "battery_cycles": "42",
        "encryption_state": "FBE Active",
        "lock_status": "CLEAR",
        "lock_detail": "FRP / MDM: Clear",
        "grade": "A",
        "status": "WIPED & VERIFIED",
        "progress": 100,
        "wipe_method": "Cryptographic Erase",
        "audit_id": None,
        "sha256_hash": "",
        "is_demo": True,
    },
    {
        "id": "demo-port-02",
        "port_label": "PORT 02 • USB-C",
        "platform": "ios",
        "make_model": "iPhone 15 Pro",
        "storage_gb": "256GB",
        "os_version": "iOS 18",
        "serial_number": "K7M4SPEC91P",
        "imei": "359182736455120",
        "battery_health_pct": "91%",
        "battery_cycles": "118",
        "encryption_state": "Data Protection AES",
        "lock_status": "CLEAR",
        "lock_detail": "Find My: OFF • MDM: None",
        "grade": "A",
        "status": "READY",
        "progress": 0,
        "wipe_method": "IPSW Clean Restore via USB-C",
        "audit_id": None,
        "sha256_hash": "",
        "is_demo": True,
    },
    {
        "id": "demo-port-03",
        "port_label": "PORT 03 • USB-C",
        "platform": "android",
        "make_model": "Google Pixel 8",
        "storage_gb": "128GB",
        "os_version": "Android 15",
        "serial_number": "3A18SPEC8003",
        "imei": "357712098341229",
        "battery_health_pct": "94%",
        "battery_cycles": "61",
        "encryption_state": "FBE Active",
        "lock_status": "CLEAR",
        "lock_detail": "ADB: Authorised • FRP Clear",
        "grade": "B",
        "status": "READY",
        "progress": 0,
        "wipe_method": "Cryptographic Erase",
        "audit_id": None,
        "sha256_hash": "",
        "is_demo": True,
    },
    {
        "id": "demo-port-04",
        "port_label": "PORT 04 • USB-C",
        "platform": "ios",
        "make_model": "iPhone 15",
        "storage_gb": "128GB",
        "os_version": "iOS 18",
        "serial_number": "M9L2LOCK04X",
        "imei": "358844112299007",
        "battery_health_pct": "88%",
        "battery_cycles": "205",
        "encryption_state": "Data Protection AES",
        "lock_status": "LOCKED",
        "lock_detail": "Find My: ON (Blocked) • MDM: Supervised",
        "grade": "B",
        "status": "LOCKED",
        "progress": 0,
        "wipe_method": "Blocked (No Bypass)",
        "audit_id": None,
        "sha256_hash": "",
        "is_demo": True,
    },
]

PORT05_PROFILES: Dict[str, Dict[str, Any]] = {
    "offline_charging": {
        "id": "demo-port-05",
        "port_label": "PORT 05 • USB-C",
        "platform": "android",
        "make_model": "Samsung Galaxy S23 (Offline Charging / ADB Off)",
        "storage_gb": "128GB",
        "os_version": "Android USB",
        "serial_number": "R3CT05OFFLINE",
        "imei": "N/A",
        "battery_health_pct": "N/A",
        "battery_cycles": "N/A",
        "encryption_state": "Unknown (ADB Off)",
        "lock_status": "GUIDANCE",
        "lock_detail": "Offline Charging / Screen PIN Locked",
        "grade": "B",
        "status": "OFFLINE / CHARGING",
        "progress": 0,
        "wipe_method": "Recovery / Authorised ADB",
        "usb_vid_pid": "04e8:6860",
        "usb_mode": "samsung_offline",
        "demo_port05_mode": "offline_charging",
        "operator_hint": "If ON: set USB to File Transfer, turn OFF Samsung Auto Blocker (One UI 6/7), enable USB Debugging & tap Allow. If OFF/PIN-locked: hold Vol+ + Power (with USB-C plugged in) -> Wipe data/factory reset.",
        "audit_id": None,
        "sha256_hash": "",
        "is_demo": True,
    },
    "ios_recovery": {
        "id": "demo-port-05",
        "port_label": "PORT 05 • USB-C",
        "platform": "ios",
        "make_model": "iPhone 15 (Recovery Mode)",
        "storage_gb": "128GB",
        "os_version": "iOS Recovery",
        "serial_number": "K8REC05IPH15",
        "imei": "359001122334455",
        "battery_health_pct": "N/A",
        "battery_cycles": "N/A",
        "encryption_state": "Data Protection AES",
        "lock_status": "CLEAR",
        "lock_detail": "Recovery Mode (Clean IPSW Wipe Ready • iCloud checked after boot)",
        "grade": "A",
        "status": "RECOVERY_READY",
        "progress": 0,
        "wipe_method": "IPSW Clean Restore via USB-C",
        "usb_vid_pid": "05ac:1281",
        "usb_mode": "ios_recovery",
        "demo_port05_mode": "ios_recovery",
        "operator_hint": "Side button held while plugging USB-C -> Recovery Mode active! Ready for Clean IPSW Restore without screen PIN.",
        "audit_id": None,
        "sha256_hash": "",
        "is_demo": True,
    },
    "android_fastboot": {
        "id": "demo-port-05",
        "port_label": "PORT 05 • USB-C",
        "platform": "android",
        "make_model": "Google Pixel 8a (Fastboot Mode)",
        "storage_gb": "128GB",
        "os_version": "Fastboot Mode",
        "serial_number": "4109FBPIXEL8A",
        "imei": "356677889900112",
        "battery_health_pct": "N/A",
        "battery_cycles": "N/A",
        "encryption_state": "FBE Active",
        "lock_status": "CLEAR",
        "lock_detail": "Fastboot Ready (No Screen PIN Needed)",
        "grade": "A",
        "status": "RECOVERY_READY",
        "progress": 0,
        "wipe_method": "fastboot -w (Cryptographic Erase)",
        "usb_vid_pid": "18d1:4ee0",
        "usb_mode": "android_fastboot",
        "demo_port05_mode": "android_fastboot",
        "operator_hint": "Vol- held while plugging USB-C -> Fastboot Mode active! Ready for fastboot -w cryptographic erase without screen PIN.",
        "audit_id": None,
        "sha256_hash": "",
        "is_demo": True,
    },
    "samsung_download": {
        "id": "demo-port-05",
        "port_label": "PORT 05 • USB-C",
        "platform": "android",
        "make_model": "Samsung Galaxy S23 (Download / Odin Mode)",
        "storage_gb": "128GB",
        "os_version": "Download Mode",
        "serial_number": "R3CT05ODIN",
        "imei": "N/A",
        "battery_health_pct": "N/A",
        "battery_cycles": "N/A",
        "encryption_state": "FBE Active",
        "lock_status": "GUIDANCE",
        "lock_detail": "Odin / Download Mode Active",
        "grade": "B",
        "status": "GUIDANCE_NEEDED",
        "progress": 0,
        "wipe_method": "Samsung Recovery Wipe",
        "usb_vid_pid": "04e8:685d",
        "usb_mode": "samsung_download",
        "demo_port05_mode": "samsung_download",
        "operator_hint": "Download Mode active. For factory reset without PIN: hold Vol- + Power (7s) to restart, then immediately hold Vol+ + Power (with USB-C plugged in) -> Wipe data/factory reset.",
        "audit_id": None,
        "sha256_hash": "",
        "is_demo": True,
    },
}


class DemoLabState:
    """Manages simulated USB-C hub slots and background wipe progress."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.devices: Dict[str, Dict[str, Any]] = {}
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self.devices = {d["id"]: copy.deepcopy(d) for d in INITIAL_DEMO_DEVICES}
            self.devices["demo-port-05"] = copy.deepcopy(PORT05_PROFILES["offline_charging"])

    def set_demo_offline_state(self, mode: str) -> Dict[str, Any]:
        if mode not in PORT05_PROFILES:
            raise ValueError(f"Unknown PORT 05 simulation mode: {mode}")
        with self._lock:
            self.devices["demo-port-05"] = copy.deepcopy(PORT05_PROFILES[mode])
            return copy.deepcopy(self.devices["demo-port-05"])

    def list_devices(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [copy.deepcopy(d) for d in self.devices.values()]

    def get_device(self, device_id: str) -> Dict[str, Any] | None:
        with self._lock:
            d = self.devices.get(device_id)
            return copy.deepcopy(d) if d else None

    def set_grade(self, device_id: str, grade: str) -> bool:
        with self._lock:
            if device_id in self.devices and grade in ("A", "B", "C"):
                self.devices[device_id]["grade"] = grade
                return True
            return False

    def seed_initial_audit(self, db_insert_cb: Callable[[Dict[str, Any]], Dict[str, Any]]) -> None:
        """Ensure Demo PORT 01 has an initial verifiable audit log entry."""
        with self._lock:
            d1 = self.devices["demo-port-01"]
            if d1.get("audit_id") is None:
                rec = db_insert_cb(d1)
                d1["audit_id"] = rec["id"]
                d1["sha256_hash"] = rec["sha256_hash"]

    def start_simulated_wipe(
        self,
        device_id: str,
        step_sleep: float,
        on_complete: Callable[[Dict[str, Any]], None],
        log_cb: Callable[[str], None],
    ) -> None:
        with self._lock:
            dev = self.devices.get(device_id)
            if not dev:
                raise KeyError("Device not found.")
            if dev["lock_status"] != "CLEAR":
                raise PermissionError("Owner Unlock Required (No Bypass).")
            if dev["status"] == "WIPING":
                raise RuntimeError("Wipe already in progress.")
            if dev["status"] not in ("READY", "RECOVERY_READY"):
                raise RuntimeError(f"Device not ready for wipe (status: {dev['status']}).")
            dev["status"] = "WIPING"
            dev["progress"] = 5

        def _worker() -> None:
            stages = [
                (25, "Verifying USB-C transport & cryptographic keys..."),
                (55, "Executing authorised device wipe / clean restore..."),
                (85, "Verifying /data partition empty & zeroing session cache..."),
                (100, "Wipe verified — SHA-256 audit record sealed."),
            ]
            for pct, msg in stages:
                time.sleep(step_sleep)
                with self._lock:
                    cur = self.devices.get(device_id)
                    if not cur:
                        return
                    cur["progress"] = pct
                    port_lbl = cur["port_label"].split("•")[0].strip()
                log_cb(f"{port_lbl}: {msg} ({pct}%)")

            with self._lock:
                cur = self.devices[device_id]
                cur["status"] = "WIPED & VERIFIED"
                cur["progress"] = 100
                snapshot = copy.deepcopy(cur)

            on_complete(snapshot)

        t = threading.Thread(target=_worker, daemon=True)
        t.start()

    def attach_audit(self, device_id: str, audit_id: int, sha256_hash: str) -> None:
        with self._lock:
            if device_id in self.devices:
                self.devices[device_id]["audit_id"] = audit_id
                self.devices[device_id]["sha256_hash"] = sha256_hash
