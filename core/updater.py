"""On-demand GitHub Release update checker and 1-click official Google ADB/Fastboot updater."""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import stat
import subprocess
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Callable, Dict, Tuple

from core import GITHUB_REPO, __version__
from core.android_engine import find_platform_tool

GITHUB_LATEST_RELEASE_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
GITHUB_RELEASES_PAGE = f"https://github.com/{GITHUB_REPO}/releases"

PLATFORM_TOOLS_URLS = {
    "Windows": "https://dl.google.com/android/repository/platform-tools-latest-windows.zip",
    "Linux": "https://dl.google.com/android/repository/platform-tools-latest-linux.zip",
    "Darwin": "https://dl.google.com/android/repository/platform-tools-latest-darwin.zip",
}


def parse_semver(version_str: str) -> Tuple[int, int, int]:
    """Parse 'v1.2.3', '1.1.0-mvp', or 'v1.2' into a (major, minor, patch) integer tuple."""
    cleaned = str(version_str or "").strip().lstrip("vV")
    cleaned = cleaned.split("-", 1)[0].split("+", 1)[0]
    parts = [int(m) for m in re.findall(r"\d+", cleaned)[:3]]
    while len(parts) < 3:
        parts.append(0)
    return (parts[0], parts[1], parts[2])


def is_newer_version(current_ver: str, remote_tag: str) -> bool:
    """Return True strictly when remote_tag has a higher semantic version than current_ver."""
    return parse_semver(remote_tag) > parse_semver(current_ver)


def check_github_release(
    current_ver: str = __version__,
    api_url: str = GITHUB_LATEST_RELEASE_API,
    opener: urllib.request.OpenerDirector | None = None,
) -> Dict[str, Any]:
    """
    Query GitHub Releases API on explicit user request (or opt-in startup check).
    Never sends any device telemetry — standard GET request only.
    """
    req = urllib.request.Request(
        api_url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"SpecInfo-PhoneWipe/{current_ver}",
        },
        method="GET",
    )
    open_fn = opener.open if opener is not None else urllib.request.urlopen

    try:
        with open_fn(req, timeout=6.0) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            exc.close()
        except Exception:
            pass
        if exc.code == 404:
            return {
                "ok": True,
                "status": "no_releases_yet",
                "update_available": False,
                "current_version": current_ver,
                "latest_version": current_ver,
                "releases_url": GITHUB_RELEASES_PAGE,
                "message": f"Running v{current_ver} (no published GitHub Release tag yet).",
            }
        return {
            "ok": False,
            "status": "http_error",
            "update_available": False,
            "current_version": current_ver,
            "releases_url": GITHUB_RELEASES_PAGE,
            "error": f"GitHub API returned HTTP {exc.code}.",
        }
    except Exception as exc:
        return {
            "ok": False,
            "status": "offline",
            "update_available": False,
            "current_version": current_ver,
            "releases_url": GITHUB_RELEASES_PAGE,
            "error": f"Offline or unable to reach GitHub ({exc}).",
        }

    tag_name = str(payload.get("tag_name") or "").strip()
    latest_clean = tag_name.lstrip("vV") or current_ver
    newer = is_newer_version(current_ver, tag_name)
    html_url = str(payload.get("html_url") or GITHUB_RELEASES_PAGE)
    published_at = str(payload.get("published_at") or "")[:10]
    release_notes = str(payload.get("body") or "").strip()

    # Prefer Windows Portable .zip asset if attached to the release
    download_url = html_url
    asset_name = ""
    asset_size_mb = 0.0
    for asset in payload.get("assets") or []:
        name = str(asset.get("name") or "")
        b_url = str(asset.get("browser_download_url") or "")
        if b_url and name.lower().endswith((".zip", ".exe")):
            download_url = b_url
            asset_name = name
            asset_size_mb = round(int(asset.get("size") or 0) / (1024 * 1024), 2)
            if "windows" in name.lower() or "portable" in name.lower():
                break

    if newer:
        msg = f"New version available: {tag_name} (installed: v{current_ver})."
        status = "update_available"
    else:
        msg = f"You are running the latest version (v{current_ver})."
        status = "up_to_date"

    return {
        "ok": True,
        "status": status,
        "update_available": newer,
        "current_version": current_ver,
        "latest_version": latest_clean,
        "tag_name": tag_name or f"v{current_ver}",
        "published_at": published_at,
        "release_notes": release_notes,
        "releases_url": html_url,
        "download_url": download_url,
        "asset_name": asset_name,
        "asset_size_mb": asset_size_mb,
        "message": msg,
    }


def get_local_adb_version(base_dir: Path) -> str:
    """Return short version string of detected adb binary, or 'not installed'."""
    adb_bin = find_platform_tool("adb", base_dir)
    if not adb_bin:
        return "not installed"
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        res = subprocess.run(
            [adb_bin, "--version"],
            capture_output=True,
            text=True,
            timeout=3.0,
            creationflags=flags,
        )
        if res.returncode == 0 and res.stdout.strip():
            first = res.stdout.splitlines()[0].strip()
            return first.replace("Android Debug Bridge version ", "ADB ")
    except Exception:
        pass
    return "installed"


def update_platform_tools_online(
    base_dir: Path, log_cb: Callable[[str], None]
) -> Dict[str, Any]:
    """
    Download official Google Android Platform Tools into ./bin/platform-tools/.
    Stops adb server first on Windows so adb.exe / DLL files are unlocked before replacement.
    """
    sys_name = platform.system()
    url = PLATFORM_TOOLS_URLS.get(sys_name)
    if not url:
        raise RuntimeError(f"Unsupported OS for automatic ADB download: {sys_name}")

    bin_dir = base_dir / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    tmp_zip = bin_dir / "platform-tools-update.part.zip"
    target_dir = bin_dir / "platform-tools"

    log_cb(f"Updater: downloading official Google platform-tools ({sys_name})...")
    req = urllib.request.Request(url, headers={"User-Agent": f"SpecInfo-PhoneWipe/{__version__}"})
    with urllib.request.urlopen(req, timeout=90.0) as resp, open(tmp_zip, "wb") as out:
        shutil.copyfileobj(resp, out)

    with zipfile.ZipFile(tmp_zip, "r") as zf:
        if zf.testzip() is not None:
            tmp_zip.unlink(missing_ok=True)
            raise RuntimeError("Downloaded platform-tools archive failed integrity check.")

    # Stop running ADB daemon so Windows releases file locks on adb.exe & AdbWinApi.dll
    existing_adb = find_platform_tool("adb", base_dir)
    if existing_adb:
        try:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
            subprocess.run(
                [existing_adb, "kill-server"],
                capture_output=True,
                timeout=5.0,
                creationflags=flags,
            )
        except Exception:
            pass

    if target_dir.exists():
        shutil.rmtree(target_dir, ignore_errors=True)

    with zipfile.ZipFile(tmp_zip, "r") as zf:
        zf.extractall(bin_dir)
    tmp_zip.unlink(missing_ok=True)

    if os.name != "nt":
        for tool in ("adb", "fastboot"):
            p = target_dir / tool
            if p.exists():
                p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    ver = get_local_adb_version(base_dir)
    log_cb(f"Updater: Google Platform Tools updated cleanly ({ver}).")
    return {"ok": True, "adb_version": ver, "message": f"Updated official Google Platform Tools ({ver})."}
