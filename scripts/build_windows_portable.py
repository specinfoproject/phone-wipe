#!/usr/bin/env python3
"""
Build a zero-install Windows 10/11 Portable package for SpecInfo PhoneWipe:
  - Compiles native SpecInfo-PhoneWipe.exe Go launcher (frameless Edge/Chrome --app + pythonw.exe)
  - Bundles official Python 3.12.8 Windows Embeddable x64 runtime
  - Bundles official Google Android Platform Tools (adb.exe & fastboot.exe)
  - Packages everything into release/SpecInfo-PhoneWipe-Windows-Portable-v1.1.zip
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BUILD_CACHE = ROOT_DIR / "build_cache"
RELEASE_DIR = ROOT_DIR / "release"
PACKAGE_NAME = "SpecInfo-PhoneWipe-Windows-Portable"
ZIP_NAME = f"{PACKAGE_NAME}-v1.1.zip"

PYTHON_EMBED_URL = "https://www.python.org/ftp/python/3.12.8/python-3.12.8-embed-amd64.zip"
PLATFORM_TOOLS_URL = "https://dl.google.com/android/repository/platform-tools-latest-windows.zip"

PYTHON_CACHE_ZIP = BUILD_CACHE / "python-embed-amd64.zip"
PLATFORM_CACHE_ZIP = BUILD_CACHE / "platform-tools-windows.zip"


def download_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest.with_suffix(".part")
    print(f"[*] Downloading: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "SpecInfo-PhoneWipe-Builder/1.1"})
    with urllib.request.urlopen(req, timeout=120) as resp, open(tmp_path, "wb") as out:
        shutil.copyfileobj(resp, out)
    # Validate downloaded ZIP integrity before replacing cache
    with zipfile.ZipFile(tmp_path, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            raise RuntimeError(f"Corrupted entry inside downloaded zip: {bad}")
    tmp_path.replace(dest)
    size_mb = dest.stat().st_size / (1024 * 1024)
    print(f"[+] Cached {dest.name} ({size_mb:.2f} MB)")


def ensure_downloads(force: bool = False) -> None:
    if force or not PYTHON_CACHE_ZIP.is_file():
        download_file(PYTHON_EMBED_URL, PYTHON_CACHE_ZIP)
    else:
        print(f"[=] Using cached {PYTHON_CACHE_ZIP.name}")

    if force or not PLATFORM_CACHE_ZIP.is_file():
        download_file(PLATFORM_TOOLS_URL, PLATFORM_CACHE_ZIP)
    else:
        print(f"[=] Using cached {PLATFORM_CACHE_ZIP.name}")


def compile_go_launcher(output_exe: Path) -> None:
    go_bin = shutil.which("go")
    if not go_bin:
        raise RuntimeError("Go compiler ('go') not found in PATH.")
    launcher_dir = ROOT_DIR / "launcher"
    env = os.environ.copy()
    env["GOOS"] = "windows"
    env["GOARCH"] = "amd64"
    env["CGO_ENABLED"] = "0"

    print(f"[*] Cross-compiling Windows launcher -> {output_exe.name}...")
    res = subprocess.run(
        [
            go_bin,
            "build",
            "-ldflags=-H=windowsgui -s -w",
            "-o",
            str(output_exe),
            ".",
        ],
        cwd=str(launcher_dir),
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if res.returncode != 0:
        raise RuntimeError(f"go build failed:\n{res.stderr or res.stdout}")
    size_kb = output_exe.stat().st_size / 1024
    print(f"[+] Built {output_exe.name} ({size_kb:.1f} KB)")


def build_portable_package() -> Path:
    if not PYTHON_CACHE_ZIP.is_file() or not PLATFORM_CACHE_ZIP.is_file():
        raise FileNotFoundError(
            "Missing cached archives in build_cache/. Run with --download-only first."
        )

    target_dir = RELEASE_DIR / PACKAGE_NAME
    if target_dir.exists():
        shutil.rmtree(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    # 1. Compile native SpecInfo-PhoneWipe.exe launcher
    compile_go_launcher(target_dir / "SpecInfo-PhoneWipe.exe")

    # 2. Extract embedded Python 3.12.8 runtime and configure python312._pth
    runtime_dir = target_dir / "runtime"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(PYTHON_CACHE_ZIP, "r") as zf:
        zf.extractall(runtime_dir)

    pth_path = runtime_dir / "python312._pth"
    pth_path.write_text("python312.zip\n.\n..\nimport site\n", encoding="utf-8")
    print("[+] Configured runtime/python312._pth")

    # 3. Extract official Google Android Platform Tools (adb.exe, fastboot.exe, DLLs)
    bin_dir = target_dir / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(PLATFORM_CACHE_ZIP, "r") as zf:
        zf.extractall(bin_dir)
    print("[+] Bundled bin/platform-tools/ (adb.exe & fastboot.exe)")

    # 4. Copy application files
    for fname in ("app.py", "Start-SpecInfo-PhoneWipe.bat", "README.md", "CHANGELOG.md", "LICENSE"):
        src = ROOT_DIR / fname
        if src.is_file():
            shutil.copy2(src, target_dir / fname)

    gh_funding = ROOT_DIR / ".github" / "FUNDING.yml"
    if gh_funding.is_file():
        (target_dir / ".github").mkdir(parents=True, exist_ok=True)
        shutil.copy2(gh_funding, target_dir / ".github" / "FUNDING.yml")

    ignore_pycache = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo")
    shutil.copytree(ROOT_DIR / "core", target_dir / "core", ignore=ignore_pycache)
    shutil.copytree(ROOT_DIR / "static", target_dir / "static", ignore=ignore_pycache)
    if (ROOT_DIR / "docs").is_dir():
        shutil.copytree(ROOT_DIR / "docs", target_dir / "docs", ignore=ignore_pycache)

    # 5. Create final distributable ZIP
    zip_out = RELEASE_DIR / ZIP_NAME
    if zip_out.exists():
        zip_out.unlink()

    print(f"[*] Creating {zip_out.name}...")
    with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for file_path in sorted(target_dir.rglob("*")):
            if file_path.is_file():
                arcname = file_path.relative_to(RELEASE_DIR)
                zf.write(file_path, arcname)

    zip_mb = zip_out.stat().st_size / (1024 * 1024)
    print(f"[+] SUCCESS: {zip_out} ({zip_mb:.2f} MB)")
    return zip_out


def main() -> int:
    parser = argparse.ArgumentParser(description="Build SpecInfo PhoneWipe Windows Portable ZIP")
    parser.add_argument("--download-only", action="store_true", help="Only download upstream archives")
    parser.add_argument("--build-only", action="store_true", help="Build from cached archives without network")
    parser.add_argument("--force-download", action="store_true", help="Re-download cached archives")
    args = parser.parse_args()

    if args.download_only and args.build_only:
        print("Cannot combine --download-only and --build-only.", file=sys.stderr)
        return 2

    if not args.build_only:
        ensure_downloads(force=args.force_download)

    if not args.download_only:
        build_portable_package()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
