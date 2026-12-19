# Wortschatz 🇩🇪

> **Platform Notice:** Wortschatz is built for **Windows 10 / 11 only** (uses Windows Credential Manager, Windows 11 DWM title-bar theming, Windows system tray notifications, and Windows autostart).

A cozy, pixel-art native desktop app (PySide6 + SQLite + Google GenAI SDK) that teaches German vocabulary at an **A2 → B1** level:
- **5 new non-repeating German words every day**, auto-generated in the background with colour-coded articles (`der`/`die`/`das`), plurals, verb forms, example sentences, memory hooks, and lookup links (Wiktionary, DWDS, dict.cc).
- **Daily German Short Story** (260–350 words) using **all 5** of today's words plus past words, complete with toggleable English translation, **Key Words**, **Difficult Words & Meanings**, and **Grammar Explained** — automatically pruned each new day.
- **Natural German Pronunciation** (offline Windows German voice if installed, otherwise free neural `de-DE-KatjaNeural` via `edge-tts`) with background pre-fetching and a bottom audio player (`« 10s`, `Play/Pause`, `10s »`, `Stop`, seek slider).
- **Clickable Flashcards**, **Daily Recap**, **Local Quiz** (0 API calls, tolerant umlaut/`ß` grading), **5-box Leitner spaced review**, **History**, and **CSV / Anki TSV exports**.
- **Performance-based level progression** (`A2 → B1`) based on words covered, quiz accuracy, and Leitner mastery.

---

## Privacy & Security

- **No progress or personal data is stored on GitHub.** The repository contains only the application source code, pixel-art assets, and tests.
- **Your Gemini API key stays strictly local:**
  - Encrypted in your **Windows Credential Manager** via `keyring` (never written to a plain-text file by the app).
  - Used only on your laptop to call Google's Gemini API directly.
  - Never logged, never committed, never shared, and no telemetry/analytics exist anywhere in the app.
- Your study database lives in your per-user folder: `%LOCALAPPDATA%\Wortschatz\Wortschatz\wortschatz.db`.

---

## Easy Installation (Windows 10 / 11)

### Option A — Recommended (`install.bat`, works with Smart App Control ON)
1. Download the latest release **Source code (zip)** from the **Releases** page (or clone the repo) and extract it to a folder.
2. Make sure **Python 3.11+** is installed ([python.org/downloads](https://www.python.org/downloads/), with **Add Python to PATH** checked).
3. Double-click **`install.bat`**.
   - Automatically creates `.venv`, installs all dependencies, creates a **Wortschatz** icon on your Desktop (using signed `pythonw.exe`), and launches the app!
4. On first launch, a guided dialog walks you through pasting your free Gemini API key.

### Option B — Standalone Release ZIP (No Python required)
1. Go to the GitHub **Releases** page and download **`Wortschatz-v1.0.0-windows.zip`**.
2. Extract the zip anywhere and double-click **`Wortschatz.exe`**.
   - *Note:* Because `Wortschatz.exe` is an unsigned local PyInstaller build, **Windows 11 Smart App Control** or **SmartScreen** may block it. If so, use **Option A** above (you do **not** need to turn off Smart App Control).

---

## First-Run Gemini API Key Setup (Free)
When you open Wortschatz for the first time, the setup dialog guides you step by step:
1. Open [Google AI Studio](https://aistudio.google.com/)
2. Sign in with your Google account
3. Click **Get API key** → **Create API key**
4. Paste it into the box and click **Save & Start Learning**

Your key is stored encrypted in **Windows Credential Manager** and never leaves your PC except to call Google's Gemini API.

---

## Running From Source & Testing

```powershell
.venv\Scripts\Activate.ps1
python main.py
```

Run tests (Gemini client is mocked — 0 real API calls):
```powershell
.venv\Scripts\python.exe -m pytest -v
```

Build release package locally (`release\Wortschatz-v1.0.0-windows.zip`):
```powershell
.\build.ps1
```

---

## Troubleshooting (Windows)

- **Notifications not popping up:** Click **Test Notification** in **Settings**. Ensure Windows **Do Not Disturb** is off and **Settings → System → Notifications** is enabled for Wortschatz / Python. For automatic midnight (`00:00`) generation, keep **Close window to system tray** enabled (and optionally enable **Start Wortschatz automatically with Windows** in **Settings**).
- **Resetting your progress:** Quit Wortschatz from the system tray and delete `%LOCALAPPDATA%\Wortschatz\Wortschatz\wortschatz.db`.
- **Optional `.env` for development:** Copy `.env.example` to `.env` if you want to override `TIMEZONE` or simulate a date with `APP_TODAY=YYYY-MM-DD`.
