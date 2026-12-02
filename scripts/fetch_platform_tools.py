#!/usr/bin/env python3
"""Download official Google Android Platform Tools (adb & fastboot) into ./bin/platform-tools/."""

from __future__ import annotations

import os
import platform
import shutil
import stat
import sys
import urllib.request
import zipfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
BIN_DIR = BASE_DIR / "bin"

URLS = {
    "Windows": "https://dl.google.com/android/repository/platform-tools-latest-windows.zip",
    "Linux": "https://dl.google.com/android/repository/platform-tools-latest-linux.zip",
    "Darwin": "https://dl.google.com/android/repository/platform-tools-latest-darwin.zip",
}


def main() -> int:
    sys_name = platform.system()
    url = URLS.get(sys_name)
    if not url:
        print(f"[ERROR] Unsupported OS: {sys_name}", file=sys.stderr)
        return 1

    BIN_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = BIN_DIR / "platform-tools-latest.zip"
    target_dir = BIN_DIR / "platform-tools"

    print(f"[*] Downloading official Google platform-tools for {sys_name}...")
    print(f"    URL: {url}")
    urllib.request.urlretrieve(url, zip_path)

    if target_dir.exists():
        shutil.rmtree(target_dir)

    print(f"[*] Extracting to {target_dir}...")
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(BIN_DIR)

    zip_path.unlink(missing_ok=True)

    if os.name != "nt":
        for tool in ("adb", "fastboot"):
            p = target_dir / tool
            if p.exists():
                p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    print("[+] Done! Official adb & fastboot are ready in ./bin/platform-tools/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
