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


_MAC_AUTOSTART_PLIST = Path.home() / "Library" / "LaunchAgents" / "com.tustisindigi.wortschatz.autostart.plist"
_MAC_DAILY_PLIST = Path.home() / "Library" / "LaunchAgents" / "com.tustisindigi.wortschatz.daily.plist"
_LINUX_DESKTOP_FILE = Path.home() / ".config" / "autostart" / "wortschatz.desktop"
_CRON_MARKER = "# WortschatzDailyRefresh"


def _background_refresh_args() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "--background-refresh"]
    py_exe = Path(sys.executable)
    if sys.platform == "win32" and py_exe.name.lower() == "python.exe":
        candidate = py_exe.with_name("pythonw.exe")
        if candidate.exists():
            py_exe = candidate
    main_script = Path(__file__).resolve().parent.parent / "main.py"
    return [str(py_exe), str(main_script), "--background-refresh"]


def _launch_args() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable]
    py_exe = Path(sys.executable)
    if sys.platform == "win32" and py_exe.name.lower() == "python.exe":
        candidate = py_exe.with_name("pythonw.exe")
        if candidate.exists():
            py_exe = candidate
    main_script = Path(__file__).resolve().parent.parent / "main.py"
    return [str(py_exe), str(main_script)]


def _write_plist(path: Path, label: str, args: list[str], run_at_load: bool = False, daily_at: Optional[tuple[int, int]] = None) -> None:
    import plistlib

    path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict = {
        "Label": label,
        "ProgramArguments": args,
        "RunAtLoad": run_at_load,
    }
    if daily_at is not None:
        payload["StartCalendarInterval"] = {"Hour": daily_at[0], "Minute": daily_at[1]}
    path.write_bytes(plistlib.dumps(payload))


def is_autostart_enabled() -> bool:
    """Return True if Wortschatz is registered to start on login (Windows, macOS, Linux)."""
    if sys.platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_RUN_KEY, 0, winreg.KEY_READ) as key:
                winreg.QueryValueEx(key, APP_NAME)
                return True
        except OSError:
            return False
    if sys.platform == "darwin":
        return _MAC_AUTOSTART_PLIST.exists()
    return _LINUX_DESKTOP_FILE.exists()


def set_autostart(enabled: bool, command: Optional[str] = None) -> bool:
    """Enable or disable starting Wortschatz on login (Windows, macOS, Linux)."""
    if sys.platform == "win32":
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

    if sys.platform == "darwin":
        try:
            if enabled:
                _write_plist(
                    _MAC_AUTOSTART_PLIST,
                    "com.tustisindigi.wortschatz.autostart",
                    _launch_args(),
                    run_at_load=True,
                )
            elif _MAC_AUTOSTART_PLIST.exists():
                _MAC_AUTOSTART_PLIST.unlink()
            return True
        except OSError:
            return False

    # Linux XDG autostart
    try:
        if enabled:
            _LINUX_DESKTOP_FILE.parent.mkdir(parents=True, exist_ok=True)
            exec_cmd = " ".join(f'"{a}"' for a in _launch_args())
            icon_path = Path(__file__).resolve().parent.parent / "assets" / "wortschatz.png"
            _LINUX_DESKTOP_FILE.write_text(
                "[Desktop Entry]\n"
                "Type=Application\n"
                "Name=Wortschatz\n"
                "Comment=Your Vocabulary Coach\n"
                f"Exec={exec_cmd}\n"
                f"Icon={icon_path}\n"
                "Terminal=false\n"
                "X-GNOME-Autostart-enabled=true\n",
                encoding="utf-8",
            )
        elif _LINUX_DESKTOP_FILE.exists():
            _LINUX_DESKTOP_FILE.unlink()
        return True
    except OSError:
        return False


def register_midnight_refresh_task() -> bool:
    """Register a silent daily 00:01 background refresh job (Windows, macOS, Linux)."""
    args = _background_refresh_args()
    if sys.platform == "win32":
        try:
            import subprocess

            task_cmd = " ".join(f'"{a}"' for a in args)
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

    if sys.platform == "darwin":
        try:
            _write_plist(
                _MAC_DAILY_PLIST,
                "com.tustisindigi.wortschatz.daily",
                args,
                run_at_load=False,
                daily_at=(0, 1),
            )
            return True
        except OSError:
            return False

    # Linux user crontab
    try:
        import subprocess

        existing = subprocess.run(["crontab", "-l"], capture_output=True, text=True, check=False)
        lines = [ln for ln in (existing.stdout or "").splitlines() if _CRON_MARKER not in ln]
        cmd_str = " ".join(f'"{a}"' for a in args)
        lines.append(f"1 0 * * * {cmd_str} {_CRON_MARKER}")
        updated = "\n".join(lines) + "\n"
        res = subprocess.run(["crontab", "-"], input=updated, text=True, capture_output=True, check=False)
        return res.returncode == 0
    except Exception:
        return False
