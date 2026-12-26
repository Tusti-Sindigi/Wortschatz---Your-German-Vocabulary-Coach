# Wortschatz — Your Vocabulary Coach

**A cozy, pixel-art desktop app for learning German, French, and Spanish — 5 new words, a fresh short story, clickable flashcards, real audio, and quick quizzes every day.**

Works on **Windows 10/11**, **macOS**, and **Linux**.

---

## How to Download & Open (No Tech Skills Needed)

Go to the **[Releases page](https://github.com/Tusti-Sindigi/Wortschatz---Your-German-Vocabulary-Coach/releases)** and pick your computer:

### Windows 10 / 11
1. Download **`Wortschatz-v1.0.0-windows.zip`**.
2. **Right-click the ZIP file → Extract All…** *(important: do not open files from inside the ZIP!)*.
3. Open the extracted folder and double-click **`Wortschatz.exe`**.
   - *Tip:* If Windows shows *"Unknown publisher"* click **More info → Run anyway**. If **Smart App Control** blocks it, download **Source code (zip)** → **Extract All…** → double-click **`install.bat`** instead (requires Python 3.11+ from [python.org](https://www.python.org/downloads/) with *"Add Python to PATH"* ticked).

### Mac (macOS)
1. Download **`Wortschatz-v1.0.0-macos.zip`**.
2. Double-click to unzip it.
3. **Right-click `Wortschatz.app` → Open** *(needed only the first time so macOS allows it)*.

### Linux
1. Download **`Wortschatz-v1.0.0-linux.tar.gz`**.
2. Extract it and run `./Wortschatz/Wortschatz` (or download Source code and run `bash install.sh`).

---

## First-Time Setup (Free, Takes ~30 Seconds)

When Wortschatz opens, a simple **2-step wizard** pops up right away:
1. Pick the language you want to learn: **German**, **French**, or **Spanish**.
2. Click **Open Google AI Studio**, sign in with Google, press **Create API key**, copy the code, and paste it into Wortschatz *(it even detects the code you copied automatically!)*.

Click **Connect & Start Learning** — Wortschatz verifies the code instantly and creates your first **5 words** and **short story**.

### Is it free and private?
- **100% Free:** Uses ~3 requests per day (well within Google's free tier). Flashcards, quizzes, history, and voice are unlimited and free.
- **100% Private:** Your code is saved encrypted in your **computer's built-in password vault** (Windows Credential Manager / macOS Keychain / Linux Keyring). Nothing about you or your progress is stored on GitHub.

---

## What's Inside

- **Today:** **5 new words every day** (never repeated) with colour-coded articles, plurals, pronunciation hints, example sentences, memory hooks, dictionary links, and **Listen**.
- **Stories:** **One fresh short story (320–420 words)** every day based on **today's topic** and using **all 5** of today's words — complete with toggleable English translation, **Key Words**, **Difficult Words & Meanings**, **Grammar Explained** (tailored to your level), and a **Quick Check** question. Old stories clear automatically the next day.
- **Flashcards:** Compact clickable cards — click to flip between the word and English, jump to cards `1`–`5`, and mark what you knew.
- **Test:** Quick ~10-question local quiz mixing **today's 5 words + up to 5 due older words** from previous days. English keyboards are fully supported (`ss` for `ß`, plain letters for `ä/ö/ü` and French/Spanish accents are always marked correct!).
- **History:** Clean day-by-day log showing **Day X · DD/MM/YYYY**, total words learned, daily streak, accuracy, and words you keep missing.
- **Settings:** Pick **Difficulty Level** (`A1` through `C2`, plus auto-progressions like `A1 → A2`, `A2 → B1`, `B1 → B2`, `B2 → C1`, `C1 → C2`), search **100+ alphabetical topics**, switch languages *(takes effect the next day so you don't waste daily requests)*, set reminders, update your Google code, or export to **Excel/Google Sheets (CSV)** or **Anki (TSV)**.

---

## Troubleshooting

- **No sound on Listen?** Make sure you have internet the first time a word or story plays (after that it's cached for instant replay). The player bar (**« 10s**, **Play/Pause**, **10s »**, **Stop**, progress slider) appears at the bottom when you click **Listen** and hides when you click **Stop**.
- **Want to start over?** Quit Wortschatz from the system tray and delete the `wortschatz.db` file inside your app data folder:
  - Windows: `%LOCALAPPDATA%\Wortschatz\Wortschatz\wortschatz.db`
  - Mac: `~/Library/Application Support/Wortschatz/wortschatz.db`
  - Linux: `~/.local/share/Wortschatz/wortschatz.db`

---

## For Developers

```bash
# Run from source (Windows: .venv\Scripts\python.exe main.py)
python main.py

# Run all 17 tests (mocked API — no real calls)
python -m pytest -v
```
