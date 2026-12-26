"""Lightweight in-app update checker and in-place upgrader (stdlib only)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


APP_VERSION = "1.0.0"
GITHUB_REPO = "Tusti-Sindigi/Wortschatz---Your-German-Vocabulary-Coach"
LATEST_RELEASE_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_PAGE_URL = f"https://github.com/{GITHUB_REPO}/releases"


@dataclass(frozen=True)
class UpdateInfo:
    """Metadata describing an available newer release."""

    latest_version: str
    tag_name: str
    release_url: str
    asset_url: Optional[str] = None
    asset_name: Optional[str] = None


def parse_version(version_str: str) -> tuple[int, ...]:
    """Parse a version tag like 'v1.2.3' or '1.2' into a comparable integer tuple."""
    cleaned = (version_str or "").strip().lstrip("vV")
    parts: list[int] = []
    for piece in cleaned.split("."):
        digits = ""
        for ch in piece:
            if ch.isdigit():
                digits += ch
            else:
                break
        if digits:
            parts.append(int(digits))
    return tuple(parts) if parts else (0,)


def is_newer_version(latest_tag: str, current_version: str = APP_VERSION) -> bool:
    """Return True if `latest_tag` is strictly newer than `current_version`."""
    return parse_version(latest_tag) > parse_version(current_version)


def _platform_asset_suffix() -> str:
    if sys.platform == "win32":
        return "-windows.zip"
    if sys.platform == "darwin":
        return "-macos.zip"
    return "-linux.tar.gz"


def check_for_update(current_version: str = APP_VERSION, timeout: float = 8.0) -> Optional[UpdateInfo]:
    """Query GitHub Releases API; return UpdateInfo if a newer version exists, else None."""
    req = urllib.request.Request(
        LATEST_RELEASE_API,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "Wortschatz-Updater"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None

    tag = str(data.get("tag_name") or "").strip()
    if not tag or not is_newer_version(tag, current_version):
        return None

    suffix = _platform_asset_suffix()
    asset_url: Optional[str] = None
    asset_name: Optional[str] = None
    for asset in data.get("assets", []):
        name = str(asset.get("name") or "")
        if name.endswith(suffix):
            asset_url = asset.get("browser_download_url")
            asset_name = name
            break

    return UpdateInfo(
        latest_version=tag.lstrip("vV"),
        tag_name=tag,
        release_url=str(data.get("html_url") or RELEASES_PAGE_URL),
        asset_url=asset_url,
        asset_name=asset_name,
    )


def apply_in_place_update(info: UpdateInfo) -> tuple[bool, str, bool]:
    """Upgrade the installed app in place without touching user progress or API key.

    Returns (success, message, should_quit_now).
    """
    # Source / install.bat / install.sh copy managed by git
    app_root = Path(__file__).resolve().parent.parent
    if not getattr(sys, "frozen", False) and (app_root / ".git").exists():
        try:
            res = subprocess.run(
                ["git", "pull", "--ff-only"],
                cwd=str(app_root),
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode == 0:
                return True, f"Updated to {info.tag_name}! Restart Wortschatz to apply the update.", False
            return False, f"Could not auto-update via git ({res.stderr.strip()}). Opening download page.", False
        except Exception as exc:
            return False, f"Could not auto-update ({exc}). Opening download page.", False

    # Packaged executable: download asset, extract, spawn helper script to replace & relaunch
    if not info.asset_url or not info.asset_name or not getattr(sys, "frozen", False):
        return False, "Please download the latest release from GitHub.", False

    try:
        tmp_dir = Path(tempfile.mkdtemp(prefix="wortschatz_update_"))
        archive_path = tmp_dir / info.asset_name
        req = urllib.request.Request(info.asset_url, headers={"User-Agent": "Wortschatz-Updater"})
        with urllib.request.urlopen(req, timeout=60.0) as resp:
            archive_path.write_bytes(resp.read())

        extract_dir = tmp_dir / "extracted"
        extract_dir.mkdir(parents=True, exist_ok=True)
        if archive_path.suffix == ".zip":
            import zipfile

            with zipfile.ZipFile(archive_path, "r") as zf:
                zf.extractall(extract_dir)
        else:
            import tarfile

            with tarfile.open(archive_path, "r:gz") as tf:
                tf.extractall(extract_dir)

        exe_path = Path(sys.executable).resolve()
        if sys.platform == "win32":
            install_dir = exe_path.parent
            script = tmp_dir / "apply_update.bat"
            script.write_text(
                "@echo off\n"
                "timeout /t 2 /nobreak >nul\n"
                f'xcopy /E /Y /I "{extract_dir}\\*" "{install_dir}\\" >nul\n'
                f'start "" "{exe_path}"\n',
                encoding="utf-8",
            )
            subprocess.Popen(["cmd", "/c", str(script)], creationflags=0x08000000)  # CREATE_NO_WINDOW
            return True, f"Installing {info.tag_name} and restarting...", True

        if sys.platform == "darwin":
            # Replace Wortschatz.app bundle
            app_bundle = exe_path.parents[2]
            new_bundle = extract_dir / "Wortschatz.app"
            script = tmp_dir / "apply_update.sh"
            script.write_text(
                "#!/usr/bin/env bash\n"
                "sleep 2\n"
                f'rm -rf "{app_bundle}"\n'
                f'mv "{new_bundle}" "{app_bundle}"\n'
                f'open "{app_bundle}"\n',
                encoding="utf-8",
            )
            script.chmod(0o755)
            subprocess.Popen(["/bin/bash", str(script)])
            return True, f"Installing {info.tag_name} and restarting...", True

        # Linux
        install_dir = exe_path.parent
        new_dir = extract_dir / "Wortschatz"
        src_dir = new_dir if new_dir.exists() else extract_dir
        script = tmp_dir / "apply_update.sh"
        script.write_text(
            "#!/usr/bin/env bash\n"
            "sleep 2\n"
            f'cp -rf "{src_dir}/." "{install_dir}/"\n'
            f'chmod +x "{exe_path}"\n'
            f'"{exe_path}" &\n',
            encoding="utf-8",
        )
        script.chmod(0o755)
        subprocess.Popen(["/bin/bash", str(script)])
        return True, f"Installing {info.tag_name} and restarting...", True

    except Exception as exc:
        return False, f"Auto-update failed ({exc}). Opening download page.", False
