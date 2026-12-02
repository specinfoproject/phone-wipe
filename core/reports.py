"""Audit A4 HTML report and batch CSV exporters (NIST SP 800-88 Rev. 1 aligned)."""

from __future__ import annotations

import csv
import html
import io
from typing import Any, Dict, List

from core.zebra_zpl import build_label_data


def render_audit_report_html(record: Dict[str, Any]) -> str:
    """Render a crisp, printable A4 audit report for a single wiped device."""
    esc = lambda v: html.escape(str(v or "N/A"))
    lbl = build_label_data(record)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>SpecInfo PhoneWipe Audit Report #{esc(record.get('id'))}</title>
  <style>
    @page {{ size: A4; margin: 16mm; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      color: #0f172a;
      background: #ffffff;
      margin: 0;
      padding: 24px;
      line-height: 1.5;
    }}
    .wrap {{ max-width: 780px; margin: 0 auto; }}
    .hdr {{
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      border-bottom: 2px solid #0f172a;
      padding-bottom: 14px;
      margin-bottom: 20px;
    }}
    .brand {{ font-size: 20px; font-weight: 800; letter-spacing: -0.02em; }}
    .sub {{ font-size: 12px; color: #475569; margin-top: 2px; }}
    .badge {{
      background: #ecfdf5;
      color: #065f46;
      border: 1px solid #10b981;
      padding: 6px 12px;
      border-radius: 6px;
      font-weight: 700;
      font-size: 13px;
    }}
    table {{ width: 100%; border-collapse: collapse; margin: 16px 0; }}
    th, td {{
      text-align: left;
      padding: 9px 12px;
      border-bottom: 1px solid #e2e8f0;
      font-size: 13px;
    }}
    th {{ width: 34%; color: #475569; font-weight: 600; background: #f8fafc; }}
    td.mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }}
    .hash-box {{
      background: #f8fafc;
      border: 1px solid #cbd5e1;
      border-radius: 6px;
      padding: 12px 14px;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 12px;
      word-break: break-all;
      margin-top: 16px;
    }}
    .notice {{
      margin-top: 20px;
      padding: 12px 14px;
      background: #f1f5f9;
      border-left: 4px solid #0284c7;
      font-size: 12px;
      color: #334155;
    }}
    .actions {{ margin-top: 20px; display: flex; gap: 10px; }}
    button {{
      background: #0f172a; color: #fff; border: none; padding: 9px 16px;
      border-radius: 6px; cursor: pointer; font-weight: 600;
    }}
    .hdr-right {{ display: flex; align-items: center; gap: 12px; }}
    .hdr-qr svg {{ width: 76px; height: 76px; display: block; }}
    @media print {{
      .actions {{ display: none; }}
      body {{ padding: 0; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="hdr">
      <div>
        <div class="brand">SpecInfo PhoneWipe — Device Erasure & Audit Log</div>
        <div class="sub">Open-Source MIT Edition • Local Zero-Cloud Execution • Audit ID #{esc(record.get('id'))}</div>
      </div>
      <div class="hdr-right">
        <div class="badge">{esc(record.get('wipe_status'))}</div>
        <div class="hdr-qr">{lbl['qr_svg']}</div>
      </div>
    </div>

    <table>
      <tr><th>Timestamp (UTC)</th><td class="mono">{esc(record.get('timestamp_utc'))}</td></tr>
      <tr><th>Batch / Lot ID</th><td class="mono"><strong>{esc(record.get('batch_id') or 'BATCH-01')}</strong></td></tr>
      <tr><th>USB Port</th><td class="mono">{esc(record.get('port_label'))}</td></tr>
      <tr><th>Platform / OS</th><td>{esc(record.get('platform')).upper()} — {esc(record.get('os_version'))}</td></tr>
      <tr><th>Make &amp; Model</th><td><strong>{esc(record.get('make_model'))}</strong> ({esc(record.get('storage_gb'))})</td></tr>
      <tr><th>Serial Number</th><td class="mono">{esc(record.get('serial_number'))}</td></tr>
      <tr><th>IMEI</th><td class="mono">{esc(record.get('imei'))}</td></tr>
      <tr><th>Battery Health / Cycles</th><td>{esc(record.get('battery_health_pct'))} ({esc(record.get('battery_cycles'))} cycles)</td></tr>
      <tr><th>Encryption</th><td>{esc(record.get('encryption_state'))}</td></tr>
      <tr><th>Lock Check (FRP / Find My / MDM)</th><td>{esc(record.get('lock_status'))}</td></tr>
      <tr><th>Cosmetic Grade</th><td>Grade {esc(record.get('grade'))}</td></tr>
      <tr><th>Erasure Method</th><td>{esc(record.get('wipe_method'))}</td></tr>
    </table>

    <div class="hash-box">
      <strong>SHA-256 Canonical Audit Digest:</strong><br>
      {esc(record.get('sha256_hash'))}
    </div>

    <div class="notice">
      <strong>Compliance Statement:</strong> Open-Source Self-Verified Cryptographic Erase Log (NIST SP 800-88 Rev. 1 Aligned).
      Generated locally offline by SpecInfo PhoneWipe. No security lock bypasses (FRP / iCloud / MDM) were performed or permitted.
    </div>

    <div class="actions">
      <button onclick="window.print()">Print / Save as PDF</button>
    </div>
  </div>
</body>
</html>
"""


def render_batch_csv(records: List[Dict[str, Any]]) -> str:
    """Export audit log records as RFC 4180 CSV."""
    output = io.StringIO()
    fields = [
        "id",
        "batch_id",
        "timestamp_utc",
        "port_label",
        "platform",
        "make_model",
        "storage_gb",
        "os_version",
        "serial_number",
        "imei",
        "battery_health_pct",
        "battery_cycles",
        "encryption_state",
        "lock_status",
        "grade",
        "wipe_method",
        "wipe_status",
        "sha256_hash",
        "zpl_printed",
        "is_demo",
    ]
    writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for row in records:
        writer.writerow(row)
    return output.getvalue()
