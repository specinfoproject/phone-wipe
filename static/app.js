/* SpecInfo PhoneWipe — Local Dark OLED UI + Scannable Code 128 SVG + Zebra 50x25mm Integration */

const CODE128_PATTERNS = [
  "212222","222122","222221","121223","121322","131222","122213","122312","132212","221213",
  "221312","231212","112232","122132","122231","113222","123122","123221","223211","221132",
  "221231","213212","223112","312131","311222","321122","321221","312212","322112","322211",
  "212123","212321","232121","111323","131123","131321","112313","132113","132311","211313",
  "231113","231311","112133","112331","132131","113123","113321","133121","313121","211331",
  "231131","213113","213311","213131","311123","311321","331121","312113","312311","332111",
  "314111","221411","431111","111224","111422","121124","121421","141122","141221","112214",
  "112412","122114","122411","142112","142211","241211","221114","413111","241112","134111",
  "111242","121142","121241","114212","124112","124211","411212","421112","421211","212141",
  "214121","412121","111143","111341","131141","114113","114311","411113","411311","113141",
  "114131","311141","411131","211412","211214","211232","2331112"
];

function renderCode128Svg(text) {
  const clean = String(text || "SPECINFO").replace(/[^\x20-\x7E]/g, "");
  const codes = [104]; // Start Code B
  let checksum = 104;
  for (let i = 0; i < clean.length; i++) {
    const val = clean.charCodeAt(i) - 32;
    codes.push(val);
    checksum += val * (i + 1);
  }
  codes.push(checksum % 103);
  codes.push(106); // Stop

  let x = 4;
  const rects = [];
  for (const c of codes) {
    const pat = CODE128_PATTERNS[c] || CODE128_PATTERNS[0];
    for (let j = 0; j < pat.length; j++) {
      const w = parseInt(pat[j], 10);
      if (j % 2 === 0) {
        rects.push(`<rect x="${x}" y="0" width="${w}" height="40" fill="#000"/>`);
      }
      x += w;
    }
  }
  const totalW = x + 4;
  return `<svg viewBox="0 0 ${totalW} 40" preserveAspectRatio="none" xmlns="http://www.w3.org/2000/svg">${rects.join("")}</svg>`;
}

function renderMatrixBadgeSvg(payload) {
  // Compact deterministic visual verification matrix (native ^BQ QR is used in raw ZPL)
  let hash = 2166136261;
  for (let i = 0; i < payload.length; i++) {
    hash ^= payload.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  const size = 11;
  const cells = [];
  const drawFinder = (ox, oy) => {
    for (let y = 0; y < 3; y++) {
      for (let x = 0; x < 3; x++) {
        if (x === 1 && y === 1) continue;
        cells.push(`<rect x="${ox + x}" y="${oy + y}" width="1" height="1" fill="#000"/>`);
      }
    }
    cells.push(`<rect x="${ox + 1}" y="${oy + 1}" width="1" height="1" fill="#000"/>`);
  };
  drawFinder(0, 0);
  drawFinder(size - 3, 0);
  drawFinder(0, size - 3);

  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const inFinder = (x < 3 && y < 3) || (x >= size - 3 && y < 3) || (x < 3 && y >= size - 3);
      if (inFinder) continue;
      hash ^= (x * 31 + y * 17);
      hash = Math.imul(hash, 16777619);
      if ((hash >>> 0) % 2 === 0) {
        cells.push(`<rect x="${x}" y="${y}" width="1" height="1" fill="#000"/>`);
      }
    }
  }
  return `<svg viewBox="0 0 ${size} ${size}" xmlns="http://www.w3.org/2000/svg">${cells.join("")}</svg>`;
}

const state = {
  data: null,
  activeStickerDeviceId: null,
  lastAutoStickerTs: 0,
  startupUpdateChecked: false,
  latestUpdateInfo: null,
};

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const text = await res.text();
  let json = {};
  try { json = JSON.parse(text); } catch (_) {}
  if (!res.ok) {
    throw new Error(json.error || `HTTP ${res.status}`);
  }
  return json;
}

function escapeHtml(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function openModal(id) {
  document.getElementById(id).classList.remove("hidden");
}

function closeModal(id) {
  document.getElementById(id).classList.add("hidden");
}

function renderDevices(devices) {
  const grid = document.getElementById("device-grid");
  if (!devices || devices.length === 0) {
    grid.innerHTML = `
      <div class="device-card" style="grid-column: 1 / -1; text-align:center; padding:34px;">
        <h3 style="margin:0 0 6px;">No USB-C Devices Detected</h3>
        <p style="margin:0; color:var(--text-muted); font-size:13px;">
          Plug an Android (USB Debugging) or iOS device into USB-C, or enable <strong>Demo Lab</strong> in the top bar to test wiping &amp; Zebra 50×25mm printing.
        </p>
      </div>`;
    return;
  }

  grid.innerHTML = devices.map((d) => {
    const isLocked = d.lock_status === "LOCKED" || d.status === "LOCKED";
    const isGuidance = d.status === "OFFLINE / CHARGING" || d.status === "GUIDANCE_NEEDED" || d.status === "UNAUTHORIZED";
    const isRecoveryReady = d.status === "RECOVERY_READY";
    const isWiping = d.status === "WIPING";
    const isWiped = d.status === "WIPED & VERIFIED";

    let cardClass = "device-card";
    let statusClass = "status-pill status-ready";
    if (isWiping) { cardClass += " is-wiping"; statusClass = "status-pill status-wiping"; }
    else if (isWiped) { cardClass += " is-wiped"; statusClass = "status-pill status-wiped"; }
    else if (isRecoveryReady) { statusClass = "status-pill status-recovery"; }
    else if (isLocked) { cardClass += " is-locked"; statusClass = "status-pill status-locked"; }
    else if (isGuidance) { statusClass = "status-pill status-offline"; }

    const statusLabel = isWiping
      ? `WIPING — ${d.progress}%`
      : (isLocked ? "FIND MY / MDM LOCKED" : escapeHtml(d.status));

    const batLine = d.battery_cycles && d.battery_cycles !== "N/A"
      ? `${escapeHtml(d.battery_health_pct)} (${escapeHtml(d.battery_cycles)} cycles)`
      : escapeHtml(d.battery_health_pct);

    const usbBadge = d.usb_vid_pid
      ? `<span class="usb-tag">USB ${escapeHtml(d.usb_vid_pid)}</span>`
      : "";

    const simSwitcherHtml = d.id === "demo-port-05" ? `
      <div class="sim-switcher">
        <span>Simulate USB State:</span>
        ${[
          ["offline_charging", "Offline Charging"],
          ["ios_recovery", "iOS Recovery"],
          ["android_fastboot", "Fastboot"],
          ["samsung_download", "Samsung Download"],
        ].map(([mode, lbl]) => `
          <button class="sim-btn ${d.demo_port05_mode === mode ? "active" : ""}" onclick="setPort05Mode('${mode}')">${lbl}</button>
        `).join("")}
      </div>` : "";

    const hintHtml = d.operator_hint ? `
      <div class="operator-hint">
        <strong>Bench Guidance:</strong> ${escapeHtml(d.operator_hint)}
      </div>` : "";

    const progressHtml = isWiping ? `
      <div class="progress-wrap">
        <div class="progress-track">
          <div class="progress-fill" style="width: ${Number(d.progress) || 5}%"></div>
        </div>
        <div class="progress-caption">${escapeHtml(d.wipe_method)} via USB-C</div>
      </div>` : "";

    const androidRebootBtns = (d.platform === "android" && !isGuidance && !isLocked && !isWiping && !isRecoveryReady) ? `
      <div class="reboot-row">
        <button class="btn-mini" title="Reboot via ADB into Recovery Mode" onclick="rebootAndroid('${escapeHtml(d.id)}', 'recovery')">↻ Recovery</button>
        <button class="btn-mini" title="Reboot via ADB into Fastboot / Bootloader" onclick="rebootAndroid('${escapeHtml(d.id)}', 'bootloader')">↻ Fastboot</button>
      </div>` : "";

    let actionsHtml = "";
    if (isLocked) {
      actionsHtml = `<div class="locked-banner">Owner Unlock Required (No Bypass)</div>`;
    } else if (isGuidance) {
      actionsHtml = `<div class="locked-banner">Follow Bench Guidance Above to Enter Wipe Mode</div>`;
    } else if (isWiping) {
      actionsHtml = `<button class="btn btn-ghost" disabled style="width:100%;">Wiping &amp; Verifying...</button>`;
    } else if (isWiped) {
      const pdfBtn = d.audit_id
        ? `<a class="btn btn-ghost" href="/api/report/${encodeURIComponent(d.audit_id)}" target="_blank">Audit PDF</a>`
        : "";
      actionsHtml = `
        ${androidRebootBtns}
        ${pdfBtn}
        <button class="btn btn-outline-teal" onclick="openStickerModal('${escapeHtml(d.id)}')">🖨️ Print 50×25mm Sticker</button>
      `;
    } else {
      const wipeLabel = isRecoveryReady ? "Start Recovery Wipe (No PIN)" : "Start Wipe & Verify";
      actionsHtml = `
        ${androidRebootBtns}
        <button class="btn btn-ghost" onclick="openStickerModal('${escapeHtml(d.id)}')">Preview 50×25mm</button>
        <button class="btn btn-primary-teal" onclick="startWipe('${escapeHtml(d.id)}')">${wipeLabel}</button>
      `;
    }

    const gradeBtns = ["A", "B", "C"].map((g) => `
      <button class="grade-btn ${d.grade === g ? "active" : ""}" onclick="setGrade('${escapeHtml(d.id)}', '${g}')">${g}</button>
    `).join("");

    return `
      <article class="${cardClass}">
        <div class="card-top">
          <div>
            <div class="port-label">${escapeHtml(d.port_label)}</div>
            <div class="device-title-row">
              <h3 class="device-name">${escapeHtml(d.make_model)}</h3>
              <span class="os-tag">${escapeHtml(d.os_version)}</span>
              ${usbBadge}
            </div>
          </div>
          <span class="${statusClass}">${statusLabel}</span>
        </div>

        ${simSwitcherHtml}
        ${progressHtml}

        <div class="kv-table">
          <div class="kv-row">
            <span class="kv-key">Battery:</span>
            <span class="kv-val">${batLine}</span>
          </div>
          <div class="kv-row">
            <span class="kv-key">Serial / IMEI:</span>
            <span class="kv-val">${escapeHtml(d.serial_number)}${d.imei && d.imei !== "N/A" ? " • " + escapeHtml(d.imei) : ""}</span>
          </div>
          <div class="kv-row">
            <span class="kv-key">Encryption:</span>
            <span class="kv-val">${escapeHtml(d.encryption_state)}</span>
          </div>
          <div class="kv-row">
            <span class="kv-key">Lock Check:</span>
            <span class="kv-val ${isLocked ? "warn" : (isGuidance ? "" : "ok")}">${escapeHtml(d.lock_detail)}</span>
          </div>
        </div>

        ${hintHtml}

        <div class="card-controls">
          <div class="grade-group">
            <span>Grade:</span>
            ${gradeBtns}
          </div>
          <div class="card-actions">
            ${actionsHtml}
          </div>
        </div>
      </article>
    `;
  }).join("");
}

function renderState(data) {
  state.data = data;

  document.getElementById("hub-status-text").textContent =
    `USB-C Hub Active: ${data.connected_count} Device${data.connected_count === 1 ? "" : "s"} Connected`;

  const demoBtn = document.getElementById("btn-demo-toggle");
  demoBtn.textContent = `Demo Lab: ${data.settings.demo_mode ? "ON" : "OFF"}`;

  const t = data.tools || {};
  document.getElementById("tools-readout").textContent =
    `Tools: ADB=${t.adb_found ? (t.adb_version || "OK") : "missing"} | Fastboot=${t.fastboot_found ? "OK" : "missing"} | iOS(libimobiledevice)=${t.ios_tools_found ? "OK" : "missing"} | Zebra=${data.settings.printer_mode} (${data.settings.dpi} DPI${data.settings.auto_print_on_wipe ? ", Auto-Print ON" : ""})`;

  const verBtn = document.getElementById("btn-check-updates");
  if (!state.latestUpdateInfo || !state.latestUpdateInfo.update_available) {
    verBtn.textContent = `v${data.version} • Check Updates`;
    verBtn.classList.remove("has-update");
  }
  document.getElementById("upd-installed-ver").textContent = `v${data.version}`;
  document.getElementById("upd-adb-version").textContent = t.adb_version || (t.adb_found ? "Installed" : "Not installed");
  document.getElementById("cfg-startup-update-check").checked = !!data.settings.check_updates_on_startup;

  if (!state.startupUpdateChecked) {
    state.startupUpdateChecked = true;
    if (data.settings.check_updates_on_startup) {
      runGithubUpdateCheck(true);
    }
  }

  renderDevices(data.devices);

  const consoleEl = document.getElementById("console-bar");
  consoleEl.innerHTML = (data.logs || [])
    .map((ln) => `<div class="console-line">${escapeHtml(ln)}</div>`)
    .join("");
  consoleEl.scrollTop = consoleEl.scrollHeight;

  document.getElementById("session-summary").textContent =
    `Session: ${data.wiped_total} devices wiped cleanly • 100% Free & Open Source (Zero per-wipe fees)`;

  // If browser_50x25 auto-print triggered for a freshly completed wipe, open sticker modal automatically
  const autoStk = data.last_auto_sticker;
  if (autoStk && autoStk.ts && autoStk.ts > state.lastAutoStickerTs) {
    state.lastAutoStickerTs = autoStk.ts;
    if (autoStk.mode === "browser_50x25" || autoStk.error) {
      populateStickerModal(autoStk.device_id, autoStk.label, autoStk.zpl, data.settings.dpi, autoStk.error || "");
      openModal("modal-sticker");
    }
  }
}

async function refreshState() {
  try {
    const data = await api("/api/state");
    renderState(data);
  } catch (err) {
    console.error(err);
  }
}

async function runGithubUpdateCheck(silentOnNoUpdate = false) {
  const statusEl = document.getElementById("upd-latest-status");
  const notesEl = document.getElementById("upd-release-notes");
  const dlBtn = document.getElementById("btn-download-release");
  const relBtn = document.getElementById("btn-open-releases-page");
  const verBtn = document.getElementById("btn-check-updates");

  statusEl.className = "kv-val";
  statusEl.textContent = "Checking GitHub Releases...";
  notesEl.classList.add("hidden");
  dlBtn.classList.add("hidden");

  try {
    const res = await api("/api/update/check");
    state.latestUpdateInfo = res;
    if (res.releases_url) relBtn.href = res.releases_url;

    if (res.update_available) {
      statusEl.className = "kv-val ok";
      statusEl.textContent = `${res.tag_name} available!${res.published_at ? " (" + res.published_at + ")" : ""}`;
      verBtn.textContent = `⬆ Update ${res.tag_name} Available`;
      verBtn.classList.add("has-update");

      if (res.download_url) {
        dlBtn.href = res.download_url;
        dlBtn.textContent = res.asset_name
          ? `⬇️ Download ${res.asset_name} (${res.asset_size_mb} MB)`
          : `⬇️ Download ${res.tag_name}`;
        dlBtn.classList.remove("hidden");
      }
      if (res.release_notes) {
        notesEl.textContent = res.release_notes;
        notesEl.classList.remove("hidden");
      }
      if (silentOnNoUpdate) {
        openModal("modal-updates");
      }
    } else if (res.ok) {
      statusEl.className = "kv-val ok";
      statusEl.textContent = res.message || `Up to date (v${res.current_version})`;
    } else {
      statusEl.className = "kv-val warn";
      statusEl.textContent = res.error || "Offline / GitHub unreachable";
    }
    await refreshState();
  } catch (err) {
    statusEl.className = "kv-val warn";
    statusEl.textContent = err.message;
  }
}

window.startWipe = async function (deviceId) {
  try {
    await api("/api/wipe", {
      method: "POST",
      body: JSON.stringify({ device_id: deviceId }),
    });
    await refreshState();
  } catch (err) {
    alert(err.message);
  }
};

window.setGrade = async function (deviceId, grade) {
  try {
    await api("/api/device/grade", {
      method: "POST",
      body: JSON.stringify({ device_id: deviceId, grade }),
    });
    await refreshState();
  } catch (err) {
    alert(err.message);
  }
};

window.setPort05Mode = async function (mode) {
  try {
    await api("/api/demo/port05_mode", {
      method: "POST",
      body: JSON.stringify({ mode }),
    });
    await refreshState();
  } catch (err) {
    alert(err.message);
  }
};

window.rebootAndroid = async function (deviceId, mode) {
  try {
    await api("/api/android/reboot", {
      method: "POST",
      body: JSON.stringify({ device_id: deviceId, mode }),
    });
    await refreshState();
  } catch (err) {
    alert(err.message);
  }
};

function populateStickerModal(deviceId, label, zpl, dpi, feedbackErr = "") {
  state.activeStickerDeviceId = deviceId;
  document.getElementById("stk-title").textContent = label.title;
  document.getElementById("stk-badge").textContent = label.badge;
  document.getElementById("stk-barcode-wrap").innerHTML = renderCode128Svg(label.primary_id);
  document.getElementById("stk-id-text").textContent = `${label.id_label}: ${label.primary_id}`;
  document.getElementById("stk-qr-wrap").innerHTML = renderMatrixBadgeSvg(label.qr_payload);
  document.getElementById("stk-bat-lock").textContent = `${label.bat_line}  LOCK:${label.lock_status}`;
  document.getElementById("stk-ts-grade").textContent = `${label.timestamp}  GRD:${label.grade}  ${label.operator}`;
  document.getElementById("stk-dpi-label").textContent = `${dpi} DPI`;
  document.getElementById("stk-zpl-code").textContent = zpl;

  const fb = document.getElementById("stk-print-feedback");
  if (feedbackErr) {
    fb.className = "feedback-text err";
    fb.textContent = `RAW print warning: ${feedbackErr}`;
  } else {
    fb.className = "feedback-text";
    fb.textContent = "";
  }
}

window.openStickerModal = async function (deviceId) {
  try {
    const res = await api("/api/zebra/preview", {
      method: "POST",
      body: JSON.stringify({ device_id: deviceId }),
    });
    populateStickerModal(deviceId, res.label, res.zpl, res.dpi);
    openModal("modal-sticker");
  } catch (err) {
    alert(err.message);
  }
};

async function loadPrintersDropdown(selectedName) {
  const sel = document.getElementById("cfg-printer-select");
  try {
    const res = await api("/api/printers");
    const list = res.printers || [];
    if (list.length === 0) {
      sel.innerHTML = `<option value="">-- No OS printers detected (enter manually) --</option>`;
    } else {
      sel.innerHTML = `<option value="">-- Choose detected printer --</option>` +
        list.map((p) => `<option value="${escapeHtml(p.name)}">${escapeHtml(p.name)}</option>`).join("");
      if (selectedName) sel.value = selectedName;
    }
  } catch (_) {
    sel.innerHTML = `<option value="">-- Printer lookup failed --</option>`;
  }
}

function toggleZebraFieldGroups() {
  const mode = document.getElementById("cfg-printer-mode").value;
  document.getElementById("grp-windows-printer").style.display = mode === "windows_raw" ? "flex" : "none";
  document.getElementById("grp-tcp").style.display = mode === "tcp_raw" ? "grid" : "none";
  document.getElementById("grp-linux").style.display = mode === "linux_usb_cups" ? "flex" : "none";
}

async function openZebraSettingsModal() {
  await refreshState();
  const s = state.data.settings;
  document.getElementById("cfg-printer-mode").value = s.printer_mode;
  document.getElementById("cfg-windows-printer-name").value = s.windows_printer_name || "";
  document.getElementById("cfg-tcp-host").value = s.tcp_host || "192.168.1.50";
  document.getElementById("cfg-tcp-port").value = s.tcp_port || 9100;
  document.getElementById("cfg-linux-target").value = s.linux_device_or_queue || "/dev/usb/lp0";
  document.getElementById("cfg-dpi").value = String(s.dpi || 203);
  document.getElementById("cfg-operator-tag").value = s.operator_tag || "SPECINFO";
  document.getElementById("cfg-auto-print").checked = !!s.auto_print_on_wipe;
  document.getElementById("cfg-feedback").textContent = "";
  toggleZebraFieldGroups();
  await loadPrintersDropdown(s.windows_printer_name);
  openModal("modal-zebra");
}

function gatherSettingsFromForm() {
  return {
    printer_mode: document.getElementById("cfg-printer-mode").value,
    windows_printer_name: document.getElementById("cfg-windows-printer-name").value.trim(),
    tcp_host: document.getElementById("cfg-tcp-host").value.trim(),
    tcp_port: parseInt(document.getElementById("cfg-tcp-port").value || "9100", 10),
    linux_device_or_queue: document.getElementById("cfg-linux-target").value.trim(),
    dpi: parseInt(document.getElementById("cfg-dpi").value || "203", 10),
    operator_tag: document.getElementById("cfg-operator-tag").value.trim() || "SPECINFO",
    auto_print_on_wipe: document.getElementById("cfg-auto-print").checked,
  };
}

document.addEventListener("DOMContentLoaded", () => {
  // Close modals
  document.querySelectorAll("[data-close]").forEach((btn) => {
    btn.addEventListener("click", () => closeModal(btn.getAttribute("data-close")));
  });
  document.querySelectorAll(".modal-backdrop").forEach((bd) => {
    bd.addEventListener("click", (e) => {
      if (e.target === bd) bd.classList.add("hidden");
    });
  });

  document.getElementById("btn-refresh").addEventListener("click", refreshState);
  document.getElementById("btn-demo-toggle").addEventListener("click", async () => {
    await api("/api/demo/toggle", { method: "POST", body: "{}" });
    await refreshState();
  });
  document.getElementById("btn-demo-reset").addEventListener("click", async () => {
    await api("/api/demo/reset", { method: "POST", body: "{}" });
    state.lastAutoStickerTs = 0;
    await refreshState();
  });

  document.getElementById("btn-zebra-settings").addEventListener("click", openZebraSettingsModal);
  document.getElementById("cfg-printer-mode").addEventListener("change", toggleZebraFieldGroups);
  document.getElementById("cfg-printer-select").addEventListener("change", (e) => {
    if (e.target.value) {
      document.getElementById("cfg-windows-printer-name").value = e.target.value;
    }
  });
  document.getElementById("btn-refresh-printers").addEventListener("click", () => {
    loadPrintersDropdown(document.getElementById("cfg-windows-printer-name").value);
  });

  document.getElementById("zebra-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fb = document.getElementById("cfg-feedback");
    try {
      await api("/api/settings", {
        method: "POST",
        body: JSON.stringify(gatherSettingsFromForm()),
      });
      fb.className = "feedback-text";
      fb.textContent = "Settings saved.";
      await refreshState();
    } catch (err) {
      fb.className = "feedback-text err";
      fb.textContent = err.message;
    }
  });

  document.getElementById("btn-test-print-50x25").addEventListener("click", async () => {
    const fb = document.getElementById("cfg-feedback");
    try {
      await api("/api/settings", {
        method: "POST",
        body: JSON.stringify(gatherSettingsFromForm()),
      });
      const res = await api("/api/zebra/print", { method: "POST", body: "{}" });
      fb.className = "feedback-text";
      fb.textContent = res.message;
      if (res.mode === "browser_50x25") {
        closeModal("modal-zebra");
        populateStickerModal("", res.label, res.zpl, gatherSettingsFromForm().dpi);
        openModal("modal-sticker");
      }
      await refreshState();
    } catch (err) {
      fb.className = "feedback-text err";
      fb.textContent = err.message;
    }
  });

  document.getElementById("btn-send-zebra-raw").addEventListener("click", async () => {
    const fb = document.getElementById("stk-print-feedback");
    try {
      const res = await api("/api/zebra/print", {
        method: "POST",
        body: JSON.stringify({ device_id: state.activeStickerDeviceId || "" }),
      });
      fb.className = "feedback-text";
      fb.textContent = res.message;
      await refreshState();
    } catch (err) {
      fb.className = "feedback-text err";
      fb.textContent = err.message;
    }
  });

  document.getElementById("btn-system-print-sticker").addEventListener("click", () => {
    window.print();
  });

  document.getElementById("btn-copy-zpl").addEventListener("click", async () => {
    const code = document.getElementById("stk-zpl-code").textContent;
    await navigator.clipboard.writeText(code);
    const btn = document.getElementById("btn-copy-zpl");
    btn.textContent = "Copied!";
    setTimeout(() => { btn.textContent = "Copy ZPL"; }, 1400);
  });

  document.getElementById("btn-support-top").addEventListener("click", () => openModal("modal-support"));
  document.getElementById("btn-support-bottom").addEventListener("click", () => openModal("modal-support"));

  document.getElementById("btn-check-updates").addEventListener("click", () => {
    openModal("modal-updates");
    runGithubUpdateCheck(false);
  });

  document.getElementById("btn-run-update-check").addEventListener("click", () => {
    runGithubUpdateCheck(false);
  });

  document.getElementById("btn-view-changelog").addEventListener("click", async () => {
    const notesEl = document.getElementById("upd-release-notes");
    try {
      const res = await api("/api/changelog");
      notesEl.textContent = res.changelog || "";
      notesEl.style.maxHeight = "220px";
      notesEl.classList.remove("hidden");
    } catch (err) {
      alert(err.message);
    }
  });

  document.getElementById("cfg-startup-update-check").addEventListener("change", async (e) => {
    try {
      await api("/api/settings", {
        method: "POST",
        body: JSON.stringify({ check_updates_on_startup: e.target.checked }),
      });
      await refreshState();
    } catch (err) {
      alert(err.message);
    }
  });

  document.getElementById("btn-update-adb").addEventListener("click", async () => {
    const fb = document.getElementById("upd-adb-feedback");
    const btn = document.getElementById("btn-update-adb");
    btn.disabled = true;
    fb.className = "feedback-text";
    fb.textContent = "Downloading from dl.google.com...";
    try {
      const res = await api("/api/update/adb", { method: "POST", body: "{}" });
      fb.textContent = res.message;
      await refreshState();
    } catch (err) {
      fb.className = "feedback-text err";
      fb.textContent = err.message;
    } finally {
      btn.disabled = false;
    }
  });

  const pollTimer = setInterval(refreshState, 1500);

  document.getElementById("btn-quit-app").addEventListener("click", async () => {
    clearInterval(pollTimer);
    try {
      await api("/api/shutdown", { method: "POST", body: "{}" });
    } catch (_) {}
    document.body.innerHTML = `
      <div style="min-height:100vh;display:grid;place-items:center;background:#0b0f17;color:#f1f5f9;font-family:sans-serif;text-align:center;padding:24px;">
        <div style="background:#131a26;border:1px solid #232f45;border-radius:12px;padding:28px 32px;max-width:460px;">
          <h2 style="margin:0 0 8px;">SpecInfo PhoneWipe Stopped</h2>
          <p style="margin:0;color:#94a3b8;font-size:14px;">
            SpecInfo PhoneWipe has been stopped cleanly. You can close this window.
          </p>
        </div>
      </div>`;
    try { window.close(); } catch (_) {}
  });

  refreshState();
});
