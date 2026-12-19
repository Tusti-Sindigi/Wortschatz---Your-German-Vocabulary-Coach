# Wortschatz 🇩🇪

A native Windows desktop app (PySide6 + SQLite + Google GenAI SDK) that teaches German vocabulary at an A1–B1 level.

- **Every 3 days**, unlock and generate a fresh set of **5 non-repeating German words** with articles, plurals, pronunciation hints, example sentences, and memory hooks.
- **Every day**, review your current set in **Recap** (Learn mode on Day 1, flashcards on Days 2–3) and take a local **Test** (~10 mixed questions) powered by a 5-box **Leitner spaced-repetition** system.
- **Local & private**: database and settings live in your per-user Windows AppData folder (`%LOCALAPPDATA%\Wortschatz\Wortschatz\wortschatz.db`), and your Gemini API key is stored in the Windows Credential Manager (`keyring`).

---

## 1. Setup & Run (Windows 11)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

On first launch, a dialog prompts you for your **Gemini API key** (from [Google AI Studio](https://aistudio.google.com/)) and saves it in your OS keychain. You can also set `APP_TODAY` or other dev overrides in a `.env` file (see `.env.example`).

If you previously used the Streamlit version and have a `wortschatz.db` in the project folder, Wortschatz automatically copies it to your AppData folder on first run.

---

## 2. Build Standalone Executable (`dist\Wortschatz\`)

```powershell
.\build.ps1
```

This runs PyInstaller in one-folder windowed mode and outputs `dist\Wortschatz\Wortschatz.exe`.

### Create a Desktop Shortcut
1. Open `dist\Wortschatz\` in File Explorer.
2. Right-click `Wortschatz.exe` → **Show more options** → **Send to** → **Desktop (create shortcut)**.

---

## 3. Running Tests

```powershell
.venv\Scripts\python.exe -m pytest -v
```

---

## 4. Troubleshooting (Windows)

- **Windows SmartScreen / Antivirus warning**: Because `Wortschatz.exe` is an unsigned local PyInstaller build, Windows Defender SmartScreen may show *"Windows protected your PC"*. Click **More info** → **Run anyway** (or add an exclusion for the `dist\Wortschatz` folder if your antivirus quarantines it).
- **Installing a German (`de-DE`) voice for Listen**:
  1. Open **Windows Settings** → **Time & language** → **Speech**.
  2. Under **Manage voices**, click **Add voices**.
  3. Search for **German (Germany)**, install it, and restart Wortschatz.
  4. If no German voice is installed, Wortschatz displays a clear notice and falls back to showing the English-friendly pronunciation hint.
- **Resetting the database**: Close Wortschatz (quit from the system tray) and delete `%LOCALAPPDATA%\Wortschatz\Wortschatz\wortschatz.db`.
