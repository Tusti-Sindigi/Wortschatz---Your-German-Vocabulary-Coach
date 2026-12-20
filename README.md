# Wortschatz — Your German Vocabulary Coach

**A friendly, cozy desktop app that helps you learn German every day — 5 new words, a fresh short story, clickable flashcards, and quick quizzes.**

> **For Windows 10 and Windows 11 computers only.** *(Mac and Linux are not supported yet.)*

---

## What Can Wortschatz Do?

Every section has its own cozy pixel-art icon and works without needing any technical knowledge:

- **Today:** Learn **5 brand-new German words** every day (never repeated). Every noun shows its gender colour-coded (`der` = blue, `die` = red, `das` = green), plural, English meaning, easy pronunciation hint, example sentence, memory tip, and quick dictionary links (**Wiktionary**, **DWDS**, **dict.cc**).
- **Stories:** Read **one longer German short story (260–350 words)** every day using **all 5** of today's new words plus words from earlier days. Includes a **Show/Hide English Translation** button, **Key Words**, **Difficult Words & Meanings**, **Grammar Explained**, and a **Quick Check** question. Old stories clear automatically the next day.
- **Flashcards:** Flip through today's 5 words by clicking anywhere on the card. Jump straight to cards `1`–`5`, mark what you knew, and see an **All Done!** summary when finished.
- **Test:** Take a quick ~10-question quiz combining **today's 5 words plus up to 5 due words from previous days** (so words you struggled with come back sooner until you remember them).
- **History:** See your total words learned, daily study streak, quiz accuracy, and words you keep missing.
- **Settings:** Choose your **German Difficulty Level** (`A1`, `A1 → A2`, `A2`, `A2 → B1`, `B1`, `B1 → B2`, or `B2`), search through **95+ everyday topics**, set your daily reminder time, update your personal Gemini key, or export your word list.

### Natural German Voice & Background Updates
- **Real German Pronunciation:** Press **Listen** on any word or story to hear clear, natural German audio. A compact player bar appears at the bottom with **« 10s**, **Play/Pause**, **10s »**, **Stop**, and a progress slider.
- **Ready Every Morning Automatically:** Wortschatz quietly schedules a background refresh after midnight (`00:00`) so your fresh 5 words and story are waiting — even if you don't open the window or turn on auto-launch.

---

## How to Install (Windows 10 / 11)

### Option 1 — Easy One-Click Install *(Recommended)*
1. Open the **[Releases page](https://github.com/Tusti-Sindigi/Wortschatz---Your-German-Vocabulary-Coach/releases)** and download **Source code (zip)**.
2. Right-click the downloaded zip file → **Extract All…**.
3. If you don't already have Python installed, download **Python 3.11 or newer** from [python.org/downloads](https://www.python.org/downloads/) *(tick **"Add Python to PATH"** during setup)*.
4. Double-click **`install.bat`**.
   - It sets everything up automatically, puts a **Wortschatz** owl icon on your Desktop, and opens the app for you!

### Option 2 — Ready-Made App Zip *(No Python needed)*
1. Download **`Wortschatz-v1.0.0-windows.zip`** from the **[Releases page](https://github.com/Tusti-Sindigi/Wortschatz---Your-German-Vocabulary-Coach/releases)**.
2. Extract the zip file and double-click **`Wortschatz.exe`**.
   - *Note:* If Windows **Smart App Control** or **SmartScreen** blocks it (normal for free independent apps without a paid certificate), just use **Option 1** above — you don't need to change any Windows security settings.

---

## First Time Opening the App: Getting Your Free Google Key

Wortschatz uses Google's free **Gemini AI** to write your daily words and stories. On first launch, a simple guide pops up inside the app:

1. Open **[Google AI Studio](https://aistudio.google.com/)** and sign in with your Google account.
2. Click **Get API key** → **Create API key**.
3. Copy the key, paste it into the Wortschatz box, and click **Save & Start Learning**.

### Is It Safe & Free?
- **Yes, completely free!** Wortschatz uses only about **3 requests per day**, well within Google's free limit. Taking quizzes and flipping flashcards uses **zero** requests.
- **Yes, completely private!** Your key is saved encrypted inside **Windows' built-in password vault**, never stored on GitHub, never logged, and cannot be viewed by anyone else.
- **Your progress stays on your own computer** inside your personal Windows folder (`%LOCALAPPDATA%\Wortschatz\Wortschatz\wortschatz.db`). Nothing about you is sent to GitHub.

---

## Exporting Your Word List (Settings)
- **Spreadsheet (CSV):** Opens in Microsoft Excel or Google Sheets so you can view, print, or share your words as a table.
- **Anki Flashcards (TSV):** For the free **Anki** study app on phone or computer. Open Anki → **File → Import** → choose this file to turn your words into Anki flashcards.

---

## Quick Troubleshooting
- **No sound when clicking Listen?** Make sure you have an internet connection the first time a word or story plays (after that, it's saved on your PC for instant replay).
- **Want to start completely over?** Right-click the Wortschatz icon in your taskbar tray → **Quit**, delete `%LOCALAPPDATA%\Wortschatz\Wortschatz\wortschatz.db`, and reopen Wortschatz. *(Your saved Google key stays safe.)*
- **Notifications not showing?** Check that Windows **Do Not Disturb** is turned off and notifications are enabled in **Windows Settings → System → Notifications**.

---

## For Developers

```powershell
# Run from source
.venv\Scripts\Activate.ps1
python main.py

# Run automated tests (uses mock responses — no real API calls)
.venv\Scripts\python.exe -m pytest -v

# Build standalone Windows ZIP into release/
.\build.ps1
```
