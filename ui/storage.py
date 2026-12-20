"""Per-user app data storage, legacy DB migration, OS keychain, and autostart helpers."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import Optional

import keyring
from keyring.errors import KeyringError
from platformdirs import user_data_dir


APP_NAME = "Wortschatz"
KEYRING_SERVICE = "Wortschatz"
KEYRING_ACCOUNT = "GEMINI_API_KEY"
AUTOSTART_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def get_app_data_dir() -> Path:
    """Return the per-user application data directory."""
    path = Path(user_data_dir(APP_NAME, APP_NAME))
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_app_db_path(
    configured_db_path: Optional[Path] = None,
    data_dir: Optional[Path] = None,
) -> Path:
    """Resolve the SQLite database path in the per-user app data directory."""
    if configured_db_path is not None and str(configured_db_path) not in {"", "wortschatz.db"}:
        return configured_db_path
    base_dir = data_dir if data_dir is not None else get_app_data_dir()
    base_dir.mkdir(parents=True, exist_ok=True)
    return base_dir / "wortschatz.db"


def migrate_legacy_db(legacy_path: Path, target_path: Path) -> bool:
    """Copy an existing legacy project-local DB to the app data directory on first run."""
    if not legacy_path.exists() or not legacy_path.is_file():
        return False
    if target_path.exists():
        return False
    if legacy_path.resolve() == target_path.resolve():
        return False
    target_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(legacy_path, target_path)
    return True


def get_api_key(env_fallback: str = "") -> str:
    """Load GEMINI_API_KEY from the OS keychain, with optional .env fallback."""
    try:
        stored = keyring.get_password(KEYRING_SERVICE, KEYRING_ACCOUNT)
        if stored and stored.strip():
            return stored.strip()
    except Exception:
        pass
    return (env_fallback or "").strip()


def set_api_key(api_key: str) -> bool:
    """Store GEMINI_API_KEY securely in the OS keychain."""
    cleaned = api_key.strip()
    if not cleaned:
        return False
    try:
        keyring.set_password(KEYRING_SERVICE, KEYRING_ACCOUNT, cleaned)
        return True
    except Exception:
        return False


def clear_api_key() -> None:
    """Remove GEMINI_API_KEY from the OS keychain if present."""
    try:
        keyring.delete_password(KEYRING_SERVICE, KEYRING_ACCOUNT)
    except Exception:
        pass


def _default_autostart_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    main_script = Path(__file__).resolve().parent.parent / "main.py"
    return f'"{sys.executable}" "{main_script}"'


def is_autostart_enabled() -> bool:
    """Return True if Wortschatz is registered to start with Windows."""
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_RUN_KEY, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, APP_NAME)
            return True
    except OSError:
        return False


def set_autostart(enabled: bool, command: Optional[str] = None) -> bool:
    """Enable or disable starting Wortschatz on Windows login."""
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, command or _default_autostart_command())
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False


def register_midnight_refresh_task() -> bool:
    """Register a silent Windows Task Scheduler job that refreshes content daily at 00:01.

    This updates the local SQLite database even when the app window is completely closed
    (no auto-launch of the visible window required).
    """
    if sys.platform != "win32":
        return False
    try:
        import subprocess

        if getattr(sys, "frozen", False):
            task_cmd = f'"{sys.executable}" --background-refresh'
        else:
            pyw = Path(sys.executable)
            if pyw.name.lower() == "python.exe":
                candidate = pyw.with_name("pythonw.exe")
                if candidate.exists():
                    pyw = candidate
            main_script = Path(__file__).resolve().parent.parent / "main.py"
            task_cmd = f'"{pyw}" "{main_script}" --background-refresh'

        result = subprocess.run(
            [
                "schtasks",
                "/Create",
                "/F",
                "/SC",
                "DAILY",
                "/ST",
                "00:01",
                "/TN",
                "WortschatzDailyRefresh",
                "/TR",
                task_cmd,
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        return result.returncode == 0
    except Exception:
        return False
