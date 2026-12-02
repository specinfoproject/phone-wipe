"""Local SQLite persistence for audit logs and Zebra printer settings."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

DEFAULT_SETTINGS: Dict[str, str] = {
    "printer_mode": "windows_raw" if os.name == "nt" else "browser_50x25",
    "windows_printer_name": "",
    "tcp_host": "192.168.1.50",
    "tcp_port": "9100",
    "linux_device_or_queue": "/dev/usb/lp0",
    "dpi": "203",
    "auto_print_on_wipe": "true",
    "operator_tag": "SPECINFO",
    "active_batch_id": "BATCH-01",
    "demo_mode": "true",
    "check_updates_on_startup": "false",
}


def canonical_record_hash(payload: Dict[str, Any]) -> str:
    """Compute a deterministic SHA-256 digest over canonical audit fields."""
    hashable = {
        "timestamp_utc": payload.get("timestamp_utc", ""),
        "port_label": payload.get("port_label", ""),
        "platform": payload.get("platform", ""),
        "make_model": payload.get("make_model", ""),
        "storage_gb": payload.get("storage_gb", ""),
        "os_version": payload.get("os_version", ""),
        "serial_number": payload.get("serial_number", ""),
        "imei": payload.get("imei", ""),
        "battery_health_pct": payload.get("battery_health_pct", ""),
        "battery_cycles": payload.get("battery_cycles", ""),
        "encryption_state": payload.get("encryption_state", ""),
        "lock_status": payload.get("lock_status", ""),
        "grade": payload.get("grade", ""),
        "wipe_method": payload.get("wipe_method", ""),
        "wipe_status": payload.get("wipe_status", ""),
    }
    raw = json.dumps(hashable, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class Database:
    """Thread-safe SQLite wrapper for SpecInfo PhoneWipe."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_schema()

    @contextlib.contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=10, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp_utc TEXT NOT NULL,
                    port_label TEXT NOT NULL,
                    platform TEXT NOT NULL,
                    make_model TEXT NOT NULL,
                    storage_gb TEXT NOT NULL,
                    os_version TEXT NOT NULL,
                    serial_number TEXT NOT NULL,
                    imei TEXT NOT NULL,
                    battery_health_pct TEXT NOT NULL,
                    battery_cycles TEXT NOT NULL,
                    encryption_state TEXT NOT NULL,
                    lock_status TEXT NOT NULL,
                    grade TEXT NOT NULL,
                    wipe_method TEXT NOT NULL,
                    wipe_status TEXT NOT NULL,
                    sha256_hash TEXT NOT NULL,
                    zpl_printed INTEGER NOT NULL DEFAULT 0,
                    batch_id TEXT NOT NULL DEFAULT 'BATCH-01',
                    is_demo INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )
            existing_cols = {
                r["name"] for r in conn.execute("PRAGMA table_info(audit_logs)").fetchall()
            }
            if "batch_id" not in existing_cols:
                conn.execute(
                    "ALTER TABLE audit_logs ADD COLUMN batch_id TEXT NOT NULL DEFAULT 'BATCH-01'"
                )
            if "is_demo" not in existing_cols:
                conn.execute(
                    "ALTER TABLE audit_logs ADD COLUMN is_demo INTEGER NOT NULL DEFAULT 0"
                )
            for key, val in DEFAULT_SETTINGS.items():
                conn.execute(
                    "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                    (key, val),
                )
            conn.commit()

    def get_settings(self) -> Dict[str, Any]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
            raw = {r["key"]: r["value"] for r in rows}
        merged = dict(DEFAULT_SETTINGS)
        merged.update(raw)
        return {
            "printer_mode": merged["printer_mode"],
            "windows_printer_name": merged["windows_printer_name"],
            "tcp_host": merged["tcp_host"],
            "tcp_port": int(merged["tcp_port"] or 9100),
            "linux_device_or_queue": merged["linux_device_or_queue"],
            "dpi": int(merged["dpi"] or 203),
            "auto_print_on_wipe": merged["auto_print_on_wipe"].lower() == "true",
            "operator_tag": merged["operator_tag"],
            "active_batch_id": merged["active_batch_id"] or "BATCH-01",
            "demo_mode": merged["demo_mode"].lower() == "true",
            "check_updates_on_startup": merged["check_updates_on_startup"].lower() == "true",
        }

    def update_settings(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        allowed = set(DEFAULT_SETTINGS.keys())
        with self._lock, self._connect() as conn:
            for key, val in updates.items():
                if key not in allowed:
                    continue
                if isinstance(val, bool):
                    str_val = "true" if val else "false"
                else:
                    str_val = str(val).strip()
                conn.execute(
                    "INSERT INTO settings (key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (key, str_val),
                )
            conn.commit()
        return self.get_settings()

    def insert_audit_log(self, record: Dict[str, Any]) -> Dict[str, Any]:
        now_utc = record.get("timestamp_utc") or datetime.now(timezone.utc).strftime(
            "%Y-%m-%d %H:%M:%S UTC"
        )
        payload = {
            "timestamp_utc": now_utc,
            "port_label": str(record.get("port_label", "PORT 01 • USB-C")),
            "platform": str(record.get("platform", "android")),
            "make_model": str(record.get("make_model", "Unknown Device")),
            "storage_gb": str(record.get("storage_gb", "N/A")),
            "os_version": str(record.get("os_version", "N/A")),
            "serial_number": str(record.get("serial_number", "UNKNOWN")),
            "imei": str(record.get("imei", "")),
            "battery_health_pct": str(record.get("battery_health_pct", "N/A")),
            "battery_cycles": str(record.get("battery_cycles", "N/A")),
            "encryption_state": str(record.get("encryption_state", "N/A")),
            "lock_status": str(record.get("lock_status", "CLEAR")),
            "grade": str(record.get("grade", "A")),
            "wipe_method": str(record.get("wipe_method", "Cryptographic Erase")),
            "wipe_status": str(record.get("wipe_status", "WIPED & VERIFIED")),
        }
        digest = canonical_record_hash(payload)
        zpl_printed = 1 if record.get("zpl_printed") else 0
        is_demo = 1 if record.get("is_demo") else 0

        with self._lock, self._connect() as conn:
            raw_batch = str(record.get("batch_id") or "").strip()
            if not raw_batch:
                b_row = conn.execute(
                    "SELECT value FROM settings WHERE key = 'active_batch_id'"
                ).fetchone()
                raw_batch = (b_row["value"].strip() if b_row and b_row["value"] else "") or "BATCH-01"
            batch_id = raw_batch[:32]

            cur = conn.execute(
                """
                INSERT INTO audit_logs (
                    timestamp_utc, port_label, platform, make_model, storage_gb,
                    os_version, serial_number, imei, battery_health_pct, battery_cycles,
                    encryption_state, lock_status, grade, wipe_method, wipe_status,
                    sha256_hash, zpl_printed, batch_id, is_demo
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload["timestamp_utc"],
                    payload["port_label"],
                    payload["platform"],
                    payload["make_model"],
                    payload["storage_gb"],
                    payload["os_version"],
                    payload["serial_number"],
                    payload["imei"],
                    payload["battery_health_pct"],
                    payload["battery_cycles"],
                    payload["encryption_state"],
                    payload["lock_status"],
                    payload["grade"],
                    payload["wipe_method"],
                    payload["wipe_status"],
                    digest,
                    zpl_printed,
                    batch_id,
                    is_demo,
                ),
            )
            audit_id = cur.lastrowid
            conn.commit()
        payload["id"] = audit_id
        payload["sha256_hash"] = digest
        payload["zpl_printed"] = zpl_printed
        payload["batch_id"] = batch_id
        payload["is_demo"] = is_demo
        return payload

    def ensure_demo_seed(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """Return existing initial demo audit record if present, otherwise insert once."""
        serial = str(record.get("serial_number") or "")
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM audit_logs WHERE is_demo = 1 AND serial_number = ? ORDER BY id DESC LIMIT 1",
                (serial,),
            ).fetchone()
            if row:
                return dict(row)
        return self.insert_audit_log({**record, "is_demo": True})

    def get_max_audit_id(self) -> int:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT COALESCE(MAX(id), 0) AS max_id FROM audit_logs").fetchone()
            return int(row["max_id"]) if row else 0

    def list_batches(self) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    batch_id,
                    COUNT(*) AS total_count,
                    SUM(CASE WHEN wipe_status = 'WIPED & VERIFIED' THEN 1 ELSE 0 END) AS wiped_count,
                    SUM(CASE WHEN is_demo = 0 THEN 1 ELSE 0 END) AS physical_count,
                    MAX(timestamp_utc) AS last_timestamp
                FROM audit_logs
                GROUP BY batch_id
                ORDER BY MAX(id) DESC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def query_audit_logs(
        self,
        scope: str = "all",
        batch_id: str = "",
        date_from: str = "",
        date_to: str = "",
        min_id: int = 0,
        exclude_demo: bool = False,
        only_wiped: bool = False,
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        clauses: List[str] = []
        params: List[Any] = []

        norm_scope = (scope or "all").strip().lower()
        if norm_scope == "today":
            today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            clauses.append("substr(timestamp_utc, 1, 10) = ?")
            params.append(today_str)
        elif norm_scope == "session":
            clauses.append("id > ?")
            params.append(int(min_id))
        elif norm_scope == "batch" and batch_id.strip():
            clauses.append("UPPER(batch_id) = UPPER(?)")
            params.append(batch_id.strip())
        elif norm_scope == "date_range":
            if date_from.strip():
                clauses.append("substr(timestamp_utc, 1, 10) >= ?")
                params.append(date_from.strip()[:10])
            if date_to.strip():
                clauses.append("substr(timestamp_utc, 1, 10) <= ?")
                params.append(date_to.strip()[:10])

        if exclude_demo:
            clauses.append("is_demo = 0")
        if only_wiped:
            clauses.append("wipe_status = 'WIPED & VERIFIED'")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        limit_sql = f"LIMIT {int(limit)}" if limit is not None else ""

        sql = f"SELECT * FROM audit_logs {where_sql} ORDER BY id DESC {limit_sql}"
        with self._lock, self._connect() as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(r) for r in rows]

    def mark_zpl_printed(self, audit_id: int) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE audit_logs SET zpl_printed = 1 WHERE id = ?", (int(audit_id),)
            )
            conn.commit()

    def get_audit_log(self, audit_id: int) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM audit_logs WHERE id = ?", (int(audit_id),)
            ).fetchone()
            return dict(row) if row else None

    def list_audit_logs(self, limit: int = 200) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (int(limit),)
            ).fetchall()
            return [dict(r) for r in rows]

    def count_wiped_total(self) -> int:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM audit_logs WHERE wipe_status = 'WIPED & VERIFIED'"
            ).fetchone()
            return int(row["cnt"]) if row else 0
