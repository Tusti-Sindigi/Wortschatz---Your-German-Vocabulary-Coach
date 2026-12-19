# Wortschatz 🇩🇪

**A cozy, pixel-art native desktop app for learning German vocabulary at the A2–B1 level.**

![Platform](https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011%20Only-5C3824?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.11%2B-8B4513?style=flat-square)
![Privacy](https://img.shields.io/badge/Data-100%25%20Local-15803D?style=flat-square)
![Release](https://img.shields.io/badge/Release-v1.0.0-C69462?style=flat-square)

> **Windows Only:** Wortschatz is built specifically for **Windows 10 and Windows 11**. It uses Windows Credential Manager, Windows 11 DWM title-bar theming, the Windows system tray, and optional Windows login autostart. macOS and Linux are not currently supported.

---

## Table of Contents

- [Features & App Tour](#features--app-tour)
- [Privacy & Security](#privacy--security)
- [Installation Guide (Windows 10 / 11)](#installation-guide-windows-10--11)
- [First-Run Setup: Getting Your Free Gemini API Key](#first-run-setup-getting-your-free-gemini-api-key)
- [API Cost & Free-Tier Usage](#api-cost--free-tier-usage)
- [Recommended Daily Routine](#recommended-daily-routine)
- [Troubleshooting & FAQ](#troubleshooting--faq)
- [For Developers](#for-developers)

---

## Features & App Tour

Wortschatz runs as a native desktop app styled in a warm espresso-and-parchment pixel-art theme, with a unique pixel-art icon for every section:

| Section | What It Does |
| :--- | :--- |
| **Today** | Displays your **5 new German words for the day** (never repeated). Every noun shows colour-coded articles (`der` = blue, `die` = red, `das` = green), plural, English meaning, pronunciation hint, example sentence, memory hook, dictionary links (**Wiktionary**, **DWDS**, **dict.cc**), **Verify**, and **Flag → Replace**. |
| **Stories** | Auto-generates **one fresh, longer German short story (260–350 words)** every day using **all 5** of today's vocabulary words plus words from past days. Includes a toggleable English translation, **Key Words**, **Difficult Words & Meanings**, **Grammar Explained** (quoting exact sentences), and a **Quick Check** comprehension question. Previous days' stories are automatically cleared each new day. |
| **Flashcards** | Compact, clickable flashcards for today's 5 words. Click anywhere on the card to flip between German and English, jump directly to cards `1`–`5`, rate **I knew it / Still learning**, and see an **All Done!** summary when finished. |
| **Recap** | Local review mode built purely from your saved database (zero API calls). |
| **Test** | A ~10-question local quiz mixing **English → German**, **German → English**, **fill-in-the-blank**, **article choice** (`der`/`die`/`das`), and **plural recall**. Accepts umlaut/`ß` ASCII fallbacks (`ae`, `oe`, `ue`, `ss`) with a spelling note. Feeds old words back in via a **5-box Leitner spaced-repetition system** (1, 2, 4, 8, and 16-day intervals). |
| **History** | Tracks total words learned, daily quiz streak, overall accuracy, words you keep missing, and every past vocabulary set. |
| **Settings** | Customise words per set, days between new words, CEFR level (`Auto (A2 → B1)`, `A2`, or `B1`), theme override, **Close to tray**, **Daily reminder time**, **Test Notification**, **Start with Windows**, **Gemini API key** (OS keychain), and **CSV / Anki TSV exports**. |

### Additional Highlights
- **Natural German Audio (Free):** Plays pronunciation using an offline Windows German voice if installed, or automatically streams Microsoft's natural German neural voice (`de-DE-KatjaNeural`) via `edge-tts` — never falls back to an English accent. Audio is **pre-fetched in the background** so **Listen** plays instantly.
- **Bottom Audio Player Bar:** Appears when you click **Listen** (and hides when you click **Stop**), with **« 10s**, **Play / Pause**, **10s »**, **Stop**, and a **seekable progress slider**.
- **Automatic Midnight (`00:00`) Refresh & Notifications:** When running in the system tray, Wortschatz automatically generates the new day's 5 words and story right after midnight and pops up a Windows notification inviting you to start learning.
- **Performance-Based Leveling:** Automatically progresses from **A2 → B1** based on words covered, quiz accuracy, and Leitner mastery (instead of a rigid fixed count).

---

## Privacy & Security

Your data and API key stay **strictly on your laptop**:

- **Nothing personal is stored on GitHub.** This repository contains only application code, pixel-art assets, and tests.
- **Encrypted API key storage:** Your Gemini API key is stored inside your **Windows Credential Manager** via `keyring` — never written in plain text, never logged, and never shared with anyone. It is sent only directly from your laptop to Google's Gemini API.
- **Local database:** All vocabulary sets, stories, quiz history, and settings live locally in `%LOCALAPPDATA%\Wortschatz\Wortschatz\wortschatz.db`.
- **Zero telemetry:** No analytics, no tracking, no accounts, and no cloud servers.

---

## Installation Guide (Windows 10 / 11)

### Option A — One-Click Setup *(Recommended — works with Windows 11 Smart App Control ON)*

1. Go to the **[Releases page](https://github.com/Tusti-Sindigi/Wortschatz---Your-German-Vocabulary-Coach/releases)** and download **Source code (zip)** (or clone the repo), then extract it to a folder.
2. Ensure **Python 3.11 or newer** is installed from [python.org/downloads](https://www.python.org/downloads/) *(make sure to check **"Add Python to PATH"** during installation)*.
3. Double-click **`install.bat`**. It automatically:
   - Creates an isolated `.venv` virtual environment
   - Installs all required dependencies
   - Creates a **Wortschatz** shortcut icon on your Desktop *(pointing to the signed `pythonw.exe` launcher, so Windows 11 Smart App Control won't block it)*
   - Opens Wortschatz right away!

### Option B — Standalone Executable *(No Python required)*

1. Go to the **[Releases page](https://github.com/Tusti-Sindigi/Wortschatz---Your-German-Vocabulary-Coach/releases)** and download **`Wortschatz-v1.0.0-windows.zip`**.
2. Extract the zip file to a folder of your choice.
3. Double-click **`Wortschatz.exe`**.

> **SmartScreen / Smart App Control Note:** Because `Wortschatz.exe` is an unsigned local PyInstaller build, Windows 11 **Smart App Control** or **SmartScreen** may block it. You do **not** need to disable Smart App Control — simply use **Option A (`install.bat`)** instead.

---

## First-Run Setup: Getting Your Free Gemini API Key

When you open Wortschatz for the first time, a guided setup dialog will walk you through adding your free API key:

1. Visit **[Google AI Studio](https://aistudio.google.com/)**.
2. Sign in with your Google account.
3. Click **Get API key** → **Create API key**.
4. Copy the generated key.
5. Paste it into the Wortschatz setup dialog *(you can tick **Show key while pasting** to verify it)* and click **Save & Start Learning**.

Once saved, Wortschatz immediately generates your first 5 German words and today's short story in the background!

*(You can update or clear your API key anytime under **Settings → Gemini API Key**.)*

---

## API Cost & Free-Tier Usage

Everything Wortschatz uses is **free**:

- **Gemini API (`gemini-3.8-flash` free tier):** Typically ~20 requests/day. Wortschatz uses only **~3 requests/day** total:
  - 2 calls for today's 5 new words (generation + self-check audit)
  - 1 call for today's short story
- **Flashcards, Recap, Test, History, and Exports:** Run **100% locally** — **0 API calls**, unlimited use!
- **German Voice (`edge-tts` / `de-DE-KatjaNeural`):** Free, no API key required.

*(Check your exact live API quotas anytime in the [Google AI Studio Rate Limit Dashboard](https://aistudio.google.com/rate-limit).)*

---

## Recommended Daily Routine

1. **Today (2 min):** Read the 5 new words, click **Listen** to hear natural pronunciation, and check the memory hooks.
2. **Stories (5 min):** Read today's German short story (uses all 5 new words!). Try reading without the English translation first, then explore **Difficult Words & Meanings** and **Grammar Explained**.
3. **Flashcards (1 min):** Flip through all 5 clickable cards until you reach **All Done!**.
4. **Test (3 min):** Take the local mixed quiz to lock words into long-term memory with Leitner spaced review.

---

## Troubleshooting & FAQ

- **Notifications aren't appearing:**
  - Open **Settings** and click **Test Notification**.
  - Make sure Windows **Do Not Disturb / Focus** is turned **off**, and **Windows Settings → System → Notifications** is enabled for Wortschatz / Python.
  - Keep **Close window to system tray** checked (default) so Wortschatz stays running quietly for midnight (`00:00`) updates.
- **No sound when clicking Listen:**
  - Check your internet connection the first time a word or story plays (for `edge-tts` streaming). Audio is cached locally afterwards for instant replay.
  - For 100% offline audio, install **German (Germany)** in **Windows Settings → Time & language → Speech → Add voices**, then restart Wortschatz.
- **How do I reset all my progress?**
  - **Quit** Wortschatz from the system tray (right-click tray icon → **Quit**).
  - Delete `%LOCALAPPDATA%\Wortschatz\Wortschatz\wortschatz.db`.
  - Reopen Wortschatz to start completely fresh. *(Your API key in Windows Credential Manager is kept.)*
- **How do I export my vocabulary to Anki or Excel?**
  - Open **Settings** and click **Export CSV...** or **Export Anki TSV...**.
- **Can I simulate a future date while testing?**
  - Copy `.env.example` to `.env` and set `APP_TODAY=YYYY-MM-DD` (leave blank for normal daily use).

---

## For Developers

### Run from Source
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

### Run Tests (Gemini client is mocked — 0 API calls)
```powershell
.venv\Scripts\python.exe -m pytest -v
```

### Build Release Package Locally
```powershell
.\build.ps1
```
Outputs `dist\Wortschatz\Wortschatz.exe` and `release\Wortschatz-v1.0.0-windows.zip`. Pushing a `v*` git tag also triggers `.github/workflows/release.yml` to run tests, build the Windows ZIP, and publish a GitHub Release automatically.

### Project Structure
```text
5-german-words/
├── main.py                         # Desktop entry point (PySide6 + Windows AppUserModelID)
├── core/                           # Business logic (unchanged, 100% unit-tested)
│   ├── config.py                   # .env loader & defaults (A2->B1, 5 words/day)
│   ├── models.py                   # Pydantic schemas & lemma normalisation
│   ├── db.py                       # SQLite persistence & safe migrations
│   ├── scheduler.py                # Unlock logic & performance-based leveling
│   ├── generator.py                # Gemini word & story generation + self-check
│   ├── review.py                   # 5-box Leitner spaced review
│   ├── quiz.py                     # Local quiz builder & tolerant answer grading
│   └── export.py                   # CSV & Anki TSV exporters
├── ui/                             # Native PySide6 desktop UI
│   ├── main_window.py              # Sidebar, tray, midnight auto-refresh, API dialog
│   ├── pages.py                    # Today, Stories, Flashcards, Recap, Test, History, Settings
│   ├── theme.py                    # Warm espresso/parchment pixel-art stylesheet
│   ├── tts.py                      # Offline de-DE + edge-tts neural voice + AudioControlBar
│   ├── storage.py                  # AppData paths, DB migration, keyring, autostart
│   └── workers.py                  # QThreadPool background workers
├── assets/                         # Custom chunky pixel-art icons & mascot (.png, .ico)
├── tests/                          # pytest suite (16 tests, headless smoke test)
├── install.bat & setup.ps1         # One-click Windows installer
├── build.ps1                       # Local PyInstaller build & ZIP script
└── .github/workflows/release.yml   # Automated GitHub Actions Windows release builder
```
