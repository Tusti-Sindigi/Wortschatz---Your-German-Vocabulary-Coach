"""PySide6 UI pages for Wortschatz: Today, Recap, Test, History, Settings."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import quote

from PySide6.QtCore import Qt, QThreadPool, QTime, Signal
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QCompleter,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from core.config import AppConfig, LEVEL_MODE_OPTIONS, SUPPORTED_LANGUAGES, get_all_unique_themes
from core.db import (
    delete_setting,
    get_all_sets,
    get_all_settings,
    get_all_words,
    get_due_words,
    get_latest_set,
    get_quiz_session_dates,
    get_story_by_date,
    get_word_accuracy_stats,
    get_words_for_set,
    prune_old_stories,
    record_quiz_attempt,
    set_setting,
    update_word_status,
)
from core.export import export_anki_tsv, export_csv
from core.generator import generate_daily_story, generate_new_set, replace_flagged_word
from core.models import StoredStory, VocabSet, VocabWord
from core.quiz import QuizQuestion, build_quiz, evaluate_answer
from core.review import apply_review_result
from core.scheduler import (
    gauge_level_from_performance,
    get_schedule_state,
    get_theme_for_set,
    get_today,
)
from ui.storage import clear_api_key, is_autostart_enabled, set_api_key, set_autostart
from ui.theme import load_pixel_pixmap
from ui.tts import AudioControlBar, GermanSpeechHelper
from ui.workers import FunctionWorker


ARTICLE_STYLES = {
    "der": ("#DBEAFE", "#1E40AF", "#93C5FD"),  # soft blue
    "die": ("#FEE2E2", "#991B1B", "#FCA5A5"),  # soft red
    "das": ("#DCFCE7", "#166534", "#86EFAC"),  # soft green
    "le": ("#DBEAFE", "#1E40AF", "#93C5FD"),   # French masculine
    "el": ("#DBEAFE", "#1E40AF", "#93C5FD"),   # Spanish masculine
    "la": ("#FEE2E2", "#991B1B", "#FCA5A5"),   # French/Spanish feminine
    "l'": ("#DCFCE7", "#166534", "#86EFAC"),   # French elided
}


def _word_badge_html(word: VocabWord) -> str:
    """Return a clean, subtle HTML badge for articles or parts of speech."""
    if word.article in ARTICLE_STYLES:
        bg, fg, border = ARTICLE_STYLES[word.article]
        return (
            f"<span style='background:{bg};color:{fg};border:1px solid {border};"
            f"padding:2px 8px;border-radius:4px;font-weight:bold;font-size:12px;'>"
            f"{word.article}</span>"
        )
    return (
        f"<span style='background:#EFE3D3;color:#6E4730;border:1px solid #C6A98B;"
        f"padding:2px 8px;border-radius:4px;font-weight:bold;font-size:11px;'>"
        f"{word.pos.upper()}</span>"
    )


def _make_stat_card(label: str, value: str) -> QFrame:
    frame = QFrame()
    frame.setObjectName("statCard")
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(6, 4, 6, 4)
    lay.setSpacing(2)
    lbl = QLabel(label.upper())
    lbl.setStyleSheet("color:#7A5A42;font-size:10px;font-weight:bold;letter-spacing:1px;")
    val = QLabel(value)
    val.setStyleSheet("color:#2B1810;font-size:15px;font-weight:bold;")
    lay.addWidget(lbl)
    lay.addWidget(val)
    return frame


def _clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.deleteLater()
        elif item.layout() is not None:
            _clear_layout(item.layout())


def _make_card_frame() -> QFrame:
    frame = QFrame()
    frame.setObjectName("card")
    frame.setFrameShape(QFrame.Shape.StyledPanel)
    return frame


def _make_page_header(title_html: str, icon_filename: str) -> QWidget:
    container = QWidget()
    row = QHBoxLayout(container)
    row.setContentsMargins(0, 0, 0, 4)
    pix = load_pixel_pixmap(icon_filename, size=40)
    if not pix.isNull():
        icon_lbl = QLabel()
        icon_lbl.setPixmap(pix)
        icon_lbl.setFixedSize(44, 44)
        row.addWidget(icon_lbl)
    title_lbl = QLabel(title_html)
    row.addWidget(title_lbl)
    row.addStretch(1)
    return container


class ClickableFlashcard(QFrame):
    """A pixel-bordered flashcard that flips between German front and English back on click."""

    clicked = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setMinimumSize(460, 220)
        self.setMaximumSize(600, 280)
        self.setObjectName("flashcardFront")
        self._layout = QVBoxLayout(self)
        self._layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.tag_lbl = QLabel()
        self.tag_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._layout.addWidget(self.tag_lbl)

        self.main_lbl = QLabel()
        self.main_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.main_lbl.setWordWrap(True)
        self._layout.addWidget(self.main_lbl)

        self.sub_lbl = QLabel()
        self.sub_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sub_lbl.setWordWrap(True)
        self._layout.addWidget(self.sub_lbl)

        self.hint_lbl = QLabel()
        self.hint_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint_lbl.setStyleSheet("color:#7A5A42;font-size:12px;margin-top:12px;")
        self._layout.addWidget(self.hint_lbl)

    def show_word(self, word: VocabWord, flipped: bool) -> None:
        if not flipped:
            self.setObjectName("flashcardFront")
            self.tag_lbl.setText(_word_badge_html(word))
            self.main_lbl.setText(
                f"<span style='font-size:30px;font-weight:bold;color:#2B1810;'>{word.lemma}</span>"
            )
            self.sub_lbl.setText(
                f"<span style='color:#6E4730;font-size:14px;'>Pronunciation: <b>{word.pronunciation_hint}</b></span>"
            )
            self.hint_lbl.setText("[ Click anywhere on this card to flip for English ]")
        else:
            self.setObjectName("flashcardBack")
            self.tag_lbl.setText(
                "<span style='background:#EFE3D3;color:#5C2C0C;border:1px solid #C6A98B;"
                "padding:3px 10px;border-radius:4px;font-weight:bold;font-size:11px;'>ENGLISH</span>"
            )
            self.main_lbl.setText(
                f"<span style='font-size:28px;font-weight:bold;color:#3B1A06;'>{word.english}</span>"
            )
            extras: list[str] = []
            if word.plural and word.plural not in {"-", "—"}:
                extras.append(f"<b>Plural:</b> die {word.plural}")
            extras.append(f"<i>{word.example_de}</i><br>{word.example_en}")
            extras.append(f"<b>Hook:</b> {word.memory_hook}")
            self.sub_lbl.setText("<br>".join(extras))
            self.hint_lbl.setText("[ Click anywhere on this card to flip back to German ]")

        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class FlashcardsPage(QWidget):
    """Dedicated clickable flashcards section for the current 3-day set of 5 words."""

    def __init__(
        self,
        config: AppConfig,
        db_path: Path,
        on_data_changed: Callable[[], None],
    ) -> None:
        super().__init__()
        self.config = config
        self.db_path = db_path
        self.on_data_changed = on_data_changed
        self._words: list[VocabWord] = []
        self._idx = 0
        self._flipped = False
        self._done = False

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(10)
        root.addWidget(_make_page_header("<h2>Flashcards</h2>", "pixel_flashcards.png"))

        self.sub_lbl = QLabel()
        self.sub_lbl.setWordWrap(True)
        root.addWidget(self.sub_lbl)

        self.progress = QProgressBar()
        self.progress.setTextVisible(True)
        root.addWidget(self.progress)

        # Jump-to-card pill buttons (1..N) + Random button
        self.jump_row = QHBoxLayout()
        self.jump_row.setSpacing(6)
        self.jump_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addLayout(self.jump_row)

        # Centered compact flashcard
        card_center = QHBoxLayout()
        card_center.addStretch(1)
        self.card_widget = ClickableFlashcard()
        self.card_widget.clicked.connect(self._toggle_flip)
        card_center.addWidget(self.card_widget)
        card_center.addStretch(1)

        # Done card shown after finishing the last card
        self.done_card = _make_card_frame()
        self.done_card.setMaximumWidth(520)
        done_lay = QVBoxLayout(self.done_card)
        done_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        done_lay.setSpacing(10)
        done_title = QLabel("<h3>All Done!</h3>")
        done_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        done_lay.addWidget(done_title)
        done_msg = QLabel("You finished all flashcards for today. Great work!")
        done_msg.setAlignment(Qt.AlignmentFlag.AlignCenter)
        done_msg.setWordWrap(True)
        done_lay.addWidget(done_msg)
        restart_btn = QPushButton("↻ Back to First Card")
        restart_btn.setObjectName("primaryBtn")
        restart_btn.clicked.connect(self._restart_deck)
        done_lay.addWidget(restart_btn, alignment=Qt.AlignmentFlag.AlignCenter)
        self.done_card.hide()
        card_center.addWidget(self.done_card)

        root.addStretch(1)
        root.addLayout(card_center)
        root.addStretch(1)

        nav_row = QHBoxLayout()
        self.prev_btn = QPushButton("◀ Prev")
        self.prev_btn.clicked.connect(self._on_prev)
        self.flip_btn = QPushButton("↻ Flip Card")
        self.flip_btn.setObjectName("primaryBtn")
        self.flip_btn.clicked.connect(self._toggle_flip)
        self.next_btn = QPushButton("Next ▶")
        self.next_btn.clicked.connect(self._on_next)
        nav_row.addWidget(self.prev_btn)
        nav_row.addWidget(self.flip_btn)
        nav_row.addWidget(self.next_btn)
        root.addLayout(nav_row)

        rate_row = QHBoxLayout()
        self.knew_btn = QPushButton("★ I knew it")
        self.knew_btn.clicked.connect(lambda: self._on_mark(True))
        self.didnt_btn = QPushButton("✕ Still learning")
        self.didnt_btn.clicked.connect(lambda: self._on_mark(False))
        rate_row.addWidget(self.knew_btn)
        rate_row.addWidget(self.didnt_btn)
        root.addLayout(rate_row)

    def refresh(self) -> None:
        latest_set = get_latest_set(self.db_path)
        if latest_set is None:
            self._words = []
            self.sub_lbl.setText("No vocabulary set yet. Go to Today to generate your first 5 words!")
            self.card_widget.hide()
            self.done_card.hide()
            self.progress.hide()
            self.prev_btn.setEnabled(False)
            self.flip_btn.setEnabled(False)
            self.next_btn.setEnabled(False)
            self.knew_btn.setEnabled(False)
            self.didnt_btn.setEnabled(False)
            _clear_layout(self.jump_row)
            return

        self._words = get_words_for_set(self.db_path, latest_set.id)
        if not self._words:
            self.sub_lbl.setText("No words in current set.")
            self.card_widget.hide()
            self.done_card.hide()
            return

        self._idx = min(self._idx, len(self._words) - 1)
        self.sub_lbl.setText(
            f"<b>{latest_set.cefr}</b> · <i>{latest_set.theme}</i> — "
            f"Click the card to flip between German and English, or jump to any card."
        )
        self.progress.show()
        self._rebuild_jump_buttons()
        self._render_current()

    def _rebuild_jump_buttons(self) -> None:
        _clear_layout(self.jump_row)
        for i in range(len(self._words)):
            btn = QPushButton(str(i + 1))
            btn.setFixedWidth(36)
            if not self._done and i == self._idx:
                btn.setObjectName("primaryBtn")
            btn.clicked.connect(lambda _=False, idx=i: self._jump_to(idx))
            self.jump_row.addWidget(btn)

    def _render_current(self) -> None:
        if not self._words:
            return
        total = len(self._words)
        self.progress.setRange(1, total)

        if self._done:
            self.progress.setValue(total)
            self.progress.setFormat(f"Done! {total} / {total}")
            self.card_widget.hide()
            self.done_card.show()
            self.prev_btn.setEnabled(True)
            self.flip_btn.setEnabled(False)
            self.next_btn.setEnabled(False)
            self.knew_btn.setEnabled(False)
            self.didnt_btn.setEnabled(False)
        else:
            self.progress.setValue(self._idx + 1)
            self.progress.setFormat(f"Card {self._idx + 1} / {total}")
            self.done_card.hide()
            self.card_widget.show()
            self.card_widget.show_word(self._words[self._idx], self._flipped)
            self.prev_btn.setEnabled(self._idx > 0)
            self.flip_btn.setEnabled(True)
            self.next_btn.setEnabled(True)
            self.knew_btn.setEnabled(True)
            self.didnt_btn.setEnabled(True)

        self._rebuild_jump_buttons()

    def _jump_to(self, index: int) -> None:
        if not self._words:
            return
        self._done = False
        self._idx = max(0, min(index, len(self._words) - 1))
        self._flipped = False
        self._render_current()

    def _restart_deck(self) -> None:
        self._jump_to(0)

    def _toggle_flip(self) -> None:
        if not self._words or self._done:
            return
        self._flipped = not self._flipped
        self._render_current()

    def _on_prev(self) -> None:
        if not self._words:
            return
        if self._done:
            self._jump_to(len(self._words) - 1)
            return
        if self._idx > 0:
            self._idx -= 1
            self._flipped = False
            self._render_current()

    def _on_next(self) -> None:
        if not self._words or self._done:
            return
        if self._idx + 1 >= len(self._words):
            self._done = True
        else:
            self._idx += 1
            self._flipped = False
        self._render_current()

    def _on_mark(self, knew: bool) -> None:
        if not self._words or self._done:
            return
        today = get_today(self.config.timezone, self.config.app_today)
        word = self._words[self._idx]
        apply_review_result(self.db_path, word.id, correct=knew, today=today)
        if self._idx + 1 >= len(self._words):
            self._done = True
        else:
            self._idx += 1
            self._flipped = False
        self._render_current()
        self.on_data_changed()


class TodayPage(QWidget):
    """Displays current set metadata, unlock/generate button, and word cards."""

    def __init__(
        self,
        config: AppConfig,
        db_path: Path,
        get_key_fn: Callable[[], str],
        tts: GermanSpeechHelper,
        thread_pool: QThreadPool,
        on_data_changed: Callable[[], None],
    ) -> None:
        super().__init__()
        self.config = config
        self.db_path = db_path
        self.get_key_fn = get_key_fn
        self.tts = tts
        self.thread_pool = thread_pool
        self.on_data_changed = on_data_changed
        self._active_workers: list[FunctionWorker] = []
        self._is_generating = False
        self._auto_gen_attempted_for: Optional[int] = None

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(10)
        root.addWidget(_make_page_header("<h2>Today's Vocabulary</h2>", "pixel_today.png"))

        self.banner_lbl = QLabel()
        self.banner_lbl.setWordWrap(True)
        self.banner_lbl.setStyleSheet(
            "background:#FDECC8;border:2px solid #B45309;border-radius:4px;padding:8px;color:#5C2C0C;"
        )
        self.banner_lbl.hide()
        root.addWidget(self.banner_lbl)

        self.audit_lbl = QLabel()
        self.audit_lbl.setWordWrap(True)
        self.audit_lbl.setStyleSheet(
            "background:#E6D5C3;border:2px solid #5C3824;border-radius:4px;padding:8px;color:#2B1810;"
        )
        self.audit_lbl.hide()
        root.addWidget(self.audit_lbl)

        self.stats_row = QHBoxLayout()
        self.stats_row.setSpacing(10)
        root.addLayout(self.stats_row)

        self.meta_lbl = QLabel()
        self.meta_lbl.setWordWrap(True)
        self.meta_lbl.setStyleSheet("color:#6E4730;font-size:12px;")
        root.addWidget(self.meta_lbl)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.hide()
        root.addWidget(self.progress)

        self.generate_btn = QPushButton("✨ Generate my next set")
        self.generate_btn.setObjectName("primaryBtn")
        self.generate_btn.clicked.connect(self._on_generate_clicked)
        self.generate_btn.hide()
        root.addWidget(self.generate_btn)

        self.tts_status_lbl = QLabel()
        self.tts_status_lbl.setWordWrap(True)
        self.tts_status_lbl.setStyleSheet("color:#475569;font-style:italic;")
        self.tts_status_lbl.hide()
        root.addWidget(self.tts_status_lbl)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.cards_container = QWidget()
        self.cards_layout = QVBoxLayout(self.cards_container)
        self.cards_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll.setWidget(self.cards_container)
        root.addWidget(scroll, 1)

        self.audio_bar = AudioControlBar(self.tts)
        self.audio_bar.hide()
        root.addWidget(self.audio_bar)
        self.audio_bar.stopped.connect(self.tts_status_lbl.hide)

    def refresh(self) -> None:
        db_settings = get_all_settings(self.db_path)
        today = get_today(self.config.timezone, self.config.app_today)
        every_days = int(db_settings.get("new_set_every_days", self.config.new_set_every_days))
        manual_level = db_settings.get("manual_level")
        theme_override = db_settings.get("theme_override")

        api_key = self.get_key_fn()
        if not api_key:
            self.banner_lbl.setText(
                "Gemini API key not configured. Go to Settings to save your key in the OS keychain."
            )
            self.banner_lbl.show()
        else:
            self.banner_lbl.hide()

        latest_set = get_latest_set(self.db_path)
        schedule = get_schedule_state(latest_set, today, every_days)

        _clear_layout(self.stats_row)
        word_stats = get_word_accuracy_stats(self.db_path)
        active_level, level_reason = gauge_level_from_performance(
            word_stats=word_stats,
            covered_words_count=len(word_stats),
            manual_level=manual_level,
            base_level=self.config.start_level,
        )
        transition_labels = {
            "auto_a1_a2": "A1 → A2",
            "auto_a2_b1": "A2 → B1",
            "auto_b1_b2": "B1 → B2",
            "auto_b2_c1": "B2 → C1",
            "auto_c1_c2": "C1 → C2",
        }
        level_display = (
            transition_labels[manual_level.lower()]
            if manual_level and manual_level.lower() in transition_labels
            else active_level
        )
        if schedule.current_set is None:
            self.meta_lbl.setText("Welcome to <b>Wortschatz</b>! Generate your first words to begin.")
        else:
            cs = schedule.current_set
            all_sets = get_all_sets(self.db_path)
            first_start = all_sets[-1].start_date if all_sets else cs.start_date
            journey_day = max(1, (today - first_start).days + 1)
            unlock_txt = "Unlocked!" if schedule.is_unlocked else f"In {schedule.days_until_unlock}d"
            level_card = _make_stat_card("Level", level_display)
            level_card.setToolTip(level_reason)
            self.stats_row.addWidget(level_card)
            self.stats_row.addWidget(_make_stat_card("Day", f"Day {journey_day}"))
            self.stats_row.addWidget(_make_stat_card("Next Words", unlock_txt))
            self.meta_lbl.setText(f"Theme: <b>{cs.theme}</b> &nbsp;·&nbsp; Date: {cs.start_date.strftime('%d/%m/%Y')}")

        if schedule.is_unlocked:
            next_num = schedule.next_set_number
            word_stats = get_word_accuracy_stats(self.db_path)
            next_level, level_reason = gauge_level_from_performance(
                word_stats=word_stats,
                covered_words_count=len(word_stats),
                manual_level=manual_level,
                base_level=self.config.start_level,
            )
            next_theme = get_theme_for_set(next_num, next_level, theme_override=theme_override)
            self.generate_btn.setText(f"✨ Generate Next Words ({next_level} — {next_theme})")
            self.generate_btn.setToolTip(level_reason)
            self.generate_btn.show()
        else:
            self.generate_btn.hide()

        _clear_layout(self.cards_layout)
        if schedule.current_set is not None:
            words = get_words_for_set(self.db_path, schedule.current_set.id)
            for w in words:
                self.cards_layout.addWidget(self._build_word_card(w))
            # Pre-cache German audio in background so Listen plays instantaneously
            texts = [
                f"{w.article + ' ' if w.article else ''}{w.lemma}. {w.example_de}"
                for w in words
            ]
            self.tts.prefetch(texts)

    def _build_word_card(self, word: VocabWord) -> QFrame:
        card = _make_card_frame()
        layout = QVBoxLayout(card)
        layout.setSpacing(6)

        # Row 1: Subtle badge + Lemma (left) | status chip (right)
        top_row = QHBoxLayout()
        header = QLabel(
            f"{_word_badge_html(word)} &nbsp;"
            f"<span style='font-size:17px;font-weight:bold;color:#2B1810;'>{word.lemma}</span>"
        )
        top_row.addWidget(header)
        top_row.addStretch(1)
        status_chip = QLabel(word.status.replace("_", " "))
        status_chip.setStyleSheet(
            "background:#F3E7D8;color:#7A5A42;border:1px solid #D5BEAA;"
            "border-radius:4px;padding:1px 7px;font-size:10px;font-weight:bold;"
        )
        top_row.addWidget(status_chip)
        layout.addLayout(top_row)

        # Row 2: Meaning + compact grammar/pronunciation line
        meaning_lbl = QLabel(f"<span style='font-size:14px;'><b>{word.english}</b></span>")
        layout.addWidget(meaning_lbl)

        details: list[str] = []
        if word.plural and word.plural not in {"-", "—"}:
            details.append(f"<b>Plural:</b> die {word.plural}")
        if word.extra_forms:
            if word.extra_forms.get("present_3rd"):
                details.append(f"<b>er/sie/es:</b> {word.extra_forms['present_3rd']}")
            if word.extra_forms.get("partizip_ii"):
                details.append(f"<b>Partizip II:</b> {word.extra_forms['partizip_ii']}")
        details.append(f"<b>Say:</b> {word.pronunciation_hint}")
        details_lbl = QLabel(" &nbsp;·&nbsp; ".join(details))
        details_lbl.setStyleSheet("color:#6E4730;font-size:12px;")
        details_lbl.setWordWrap(True)
        layout.addWidget(details_lbl)

        # Row 3: Example sentence box
        ex_box = QFrame()
        ex_box.setObjectName("exampleBox")
        ex_lay = QVBoxLayout(ex_box)
        ex_lay.setContentsMargins(6, 4, 6, 4)
        ex_lbl = QLabel(f"<b>{word.example_de}</b><br><span style='color:#6E4730;'>{word.example_en}</span>")
        ex_lbl.setWordWrap(True)
        ex_lay.addWidget(ex_lbl)
        layout.addWidget(ex_box)

        hook_lbl = QLabel(f"💡 <i>{word.memory_hook}</i>")
        hook_lbl.setStyleSheet("color:#5C3824;font-size:12px;")
        hook_lbl.setWordWrap(True)
        layout.addWidget(hook_lbl)

        # Row 4: Clean action & lookup bar
        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        listen_btn = QPushButton("🔊 Listen")
        spoken = f"{word.article} {word.lemma}" if word.article else word.lemma
        listen_btn.clicked.connect(
            lambda _=False, t=f"{spoken}. {word.example_de}", h=word.pronunciation_hint: self._on_listen(t, h)
        )
        btn_row.addWidget(listen_btn)

        q_lemma = quote(word.lemma)
        cur_lang = get_all_settings(self.db_path).get("active_language", "German")
        if cur_lang == "French":
            links_html = (
                f"<a href='https://fr.wiktionary.org/wiki/{q_lemma}'>Wiktionary</a> · "
                f"<a href='https://www.larousse.fr/dictionnaires/francais/{q_lemma}'>Larousse</a> · "
                f"<a href='https://www.wordreference.com/fren/{q_lemma}'>WordReference</a>"
            )
        elif cur_lang == "Spanish":
            links_html = (
                f"<a href='https://es.wiktionary.org/wiki/{q_lemma}'>Wiktionary</a> · "
                f"<a href='https://dle.rae.es/{q_lemma}'>RAE</a> · "
                f"<a href='https://www.wordreference.com/es/en/translation.asp?spen={q_lemma}'>WordReference</a>"
            )
        else:
            links_html = (
                f"<a href='https://de.wiktionary.org/wiki/{q_lemma}'>Wiktionary</a> · "
                f"<a href='https://www.dwds.de/wb/{q_lemma}'>DWDS</a> · "
                f"<a href='https://www.dict.cc/?s={q_lemma}'>dict.cc</a>"
            )
        links_lbl = QLabel(links_html)
        links_lbl.setOpenExternalLinks(True)
        btn_row.addWidget(links_lbl)
        btn_row.addStretch(1)

        if word.status != "user_verified":
            verify_btn = QPushButton("✓ Verify")
            verify_btn.clicked.connect(lambda _=False, wid=word.id: self._on_set_status(wid, "user_verified"))
            btn_row.addWidget(verify_btn)

        if word.status != "flagged":
            flag_btn = QPushButton("⚑ Flag")
            flag_btn.clicked.connect(lambda _=False, wid=word.id: self._on_set_status(wid, "flagged"))
            btn_row.addWidget(flag_btn)
        else:
            replace_btn = QPushButton("↻ Replace")
            replace_btn.clicked.connect(lambda _=False, w=word: self._on_replace_word(w))
            btn_row.addWidget(replace_btn)

        layout.addLayout(btn_row)
        return card

    def _on_listen(self, text: str, hint: str) -> None:
        def _cb(ok: bool, msg: str) -> None:
            self.tts_status_lbl.setText(msg)
            self.tts_status_lbl.show()
            self.tts_status_lbl.setStyleSheet(
                "color:#475569;font-style:italic;" if ok else "color:#b45309;font-weight:500;"
            )

        ok, msg = self.tts.speak(text, hint, on_status=_cb)
        if ok:
            self.audio_bar.show()
        _cb(ok, msg)

    def _on_set_status(self, word_id: int, status: str) -> None:
        worker = FunctionWorker(update_word_status, self.db_path, word_id, status)
        worker.signals.finished.connect(lambda _: self._after_db_update(worker))
        worker.signals.error.connect(lambda err: self._on_worker_error(worker, err))
        self._active_workers.append(worker)
        self.thread_pool.start(worker)

    def _after_db_update(self, worker: FunctionWorker) -> None:
        if worker in self._active_workers:
            self._active_workers.remove(worker)
        self.refresh()
        self.on_data_changed()

    def _on_generate_clicked(self) -> None:
        db_settings = get_all_settings(self.db_path)
        today = get_today(self.config.timezone, self.config.app_today)
        every_days = int(db_settings.get("new_set_every_days", self.config.new_set_every_days))
        words_per_set = int(db_settings.get("words_per_set", self.config.words_per_set))
        manual_level = db_settings.get("manual_level")
        theme_override = db_settings.get("theme_override")

        latest_set = get_latest_set(self.db_path)
        schedule = get_schedule_state(latest_set, today, every_days)
        next_num = schedule.next_set_number
        word_stats = get_word_accuracy_stats(self.db_path)
        next_level, _ = gauge_level_from_performance(
            word_stats=word_stats,
            covered_words_count=len(word_stats),
            manual_level=manual_level,
            base_level=self.config.start_level,
        )
        next_theme = get_theme_for_set(next_num, next_level, theme_override=theme_override)

        if self._is_generating:
            return
        self._is_generating = True
        self.progress.show()
        self.generate_btn.setEnabled(False)
        self.audit_lbl.hide()

        chosen_lang = db_settings.get("language", "German")
        set_setting(self.db_path, "active_language", chosen_lang)
        worker = FunctionWorker(
            generate_new_set,
            db_path=self.db_path,
            api_key=self.get_key_fn(),
            model_id=self.config.gemini_model,
            set_number=next_num,
            level=next_level,
            theme=next_theme,
            words_per_set=words_per_set,
            today=today,
            language=chosen_lang,
        )
        worker.signals.finished.connect(lambda res: self._on_generate_done(worker, res))
        worker.signals.error.connect(lambda err: self._on_worker_error(worker, err))
        self._active_workers.append(worker)
        self.thread_pool.start(worker)

    def _on_generate_done(self, worker: FunctionWorker, result) -> None:
        if worker in self._active_workers:
            self._active_workers.remove(worker)
        self._is_generating = False
        self.progress.hide()
        self.generate_btn.setEnabled(True)
        if result.audit_changes:
            self.audit_lbl.setText("<b>Self-check audit notes:</b><br>• " + "<br>• ".join(result.audit_changes))
            self.audit_lbl.show()
        self.refresh()
        self.on_data_changed()

    def _on_replace_word(self, word: VocabWord) -> None:
        today = get_today(self.config.timezone, self.config.app_today)
        active_lang = get_all_settings(self.db_path).get("active_language", "German")
        self.progress.show()
        worker = FunctionWorker(
            replace_flagged_word,
            db_path=self.db_path,
            api_key=self.get_key_fn(),
            model_id=self.config.gemini_model,
            word_id=word.id,
            level=word.cefr,
            theme=word.theme,
            today=today,
            language=active_lang,
        )
        worker.signals.finished.connect(lambda res: self._on_replace_done(worker, res))
        worker.signals.error.connect(lambda err: self._on_worker_error(worker, err))
        self._active_workers.append(worker)
        self.thread_pool.start(worker)

    def _on_replace_done(self, worker: FunctionWorker, res) -> None:
        if worker in self._active_workers:
            self._active_workers.remove(worker)
        self.progress.hide()
        _, changes = res
        if changes:
            self.audit_lbl.setText("<b>Replacement audit notes:</b><br>• " + "<br>• ".join(changes))
            self.audit_lbl.show()
        self.refresh()
        self.on_data_changed()

    def _on_worker_error(self, worker: FunctionWorker, err_msg: str) -> None:
        if worker in self._active_workers:
            self._active_workers.remove(worker)
        self._is_generating = False
        self.progress.hide()
        self.generate_btn.setEnabled(True)
        QMessageBox.warning(self, "Wortschatz", err_msg)


class StoriesPage(QWidget):
    """Daily A2/B1 German short story reader with auto-refresh each day."""

    def __init__(
        self,
        config: AppConfig,
        db_path: Path,
        get_key_fn: Callable[[], str],
        tts: GermanSpeechHelper,
        thread_pool: QThreadPool,
    ) -> None:
        super().__init__()
        self.config = config
        self.db_path = db_path
        self.get_key_fn = get_key_fn
        self.tts = tts
        self.thread_pool = thread_pool
        self._active_workers: list[FunctionWorker] = []
        self._is_generating = False
        self._auto_gen_date: Optional[date] = None
        self._current_story: Optional[StoredStory] = None
        self._show_translation = False
        self._show_answer = False

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(10)

        hdr = QHBoxLayout()
        hdr.addWidget(_make_page_header("<h2>Daily Short Story</h2>", "pixel_stories.png"))
        hdr.addStretch(1)
        root.addLayout(hdr)

        self.sub_lbl = QLabel()
        self.sub_lbl.setStyleSheet("color:#6E4730;font-size:12px;")
        self.sub_lbl.setWordWrap(True)
        root.addWidget(self.sub_lbl)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.hide()
        root.addWidget(self.progress)

        self.tts_status_lbl = QLabel()
        self.tts_status_lbl.setWordWrap(True)
        self.tts_status_lbl.setStyleSheet("color:#b45309;font-size:12px;")
        self.tts_status_lbl.hide()
        root.addWidget(self.tts_status_lbl)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.body_widget = QWidget()
        self.body_layout = QVBoxLayout(self.body_widget)
        self.body_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll.setWidget(self.body_widget)
        root.addWidget(scroll, 1)

        self.audio_bar = AudioControlBar(self.tts)
        self.audio_bar.hide()
        root.addWidget(self.audio_bar)
        self.audio_bar.stopped.connect(self.tts_status_lbl.hide)

    def refresh(self) -> None:
        today = get_today(self.config.timezone, self.config.app_today)
        # Drop any previous day's story so only today's story is ever kept
        prune_old_stories(self.db_path, keep_date=today)
        today_story = get_story_by_date(self.db_path, today)

        if today_story is not None:
            self._current_story = today_story
            self._render_story(today_story)
            return

        _clear_layout(self.body_layout)
        self.sub_lbl.setText("A fresh German short story loads automatically each day.")
        self.body_layout.addWidget(QLabel("No story for today yet."))

        api_key = self.get_key_fn()
        if not api_key:
            self.sub_lbl.setText("Add your Gemini API key in Settings to auto-generate daily stories.")
            return

        # Wait until today's vocabulary words exist so ALL 5 of today's words are guaranteed in the story
        latest_set = get_latest_set(self.db_path)
        if latest_set is None:
            self.sub_lbl.setText("Generating today's 5 vocabulary words first, then your story...")
            return

    def _on_generate_clicked(self) -> None:
        if self._is_generating:
            return
        api_key = self.get_key_fn()
        if not api_key:
            return

        today = get_today(self.config.timezone, self.config.app_today)
        db_settings = get_all_settings(self.db_path)
        word_stats = get_word_accuracy_stats(self.db_path)
        level, reason = gauge_level_from_performance(
            word_stats=word_stats,
            covered_words_count=len(word_stats),
            manual_level=db_settings.get("manual_level"),
            base_level=self.config.start_level,
        )

        latest_set = get_latest_set(self.db_path)
        today_words_objs = get_words_for_set(self.db_path, latest_set.id) if latest_set else []
        today_words = [
            f"{w.article} {w.lemma}" if w.article else w.lemma
            for w in today_words_objs
        ]
        today_ids = {w.id for w in today_words_objs}
        past_words = [
            f"{w['article']} {w['lemma']}" if w["article"] else w["lemma"]
            for w in word_stats
            if w["id"] not in today_ids
        ][:20]

        self._is_generating = True
        self.progress.show()
        self.sub_lbl.setText(f"Auto-generating today's short story using all 5 words ({reason})...")

        worker = FunctionWorker(
            generate_daily_story,
            db_path=self.db_path,
            api_key=api_key,
            model_id=self.config.gemini_model,
            level=level,
            today=today,
            today_words=today_words,
            past_words=past_words,
            language=db_settings.get("active_language", db_settings.get("language", "German")),
            theme=latest_set.theme if latest_set else "everyday life",
        )
        worker.signals.finished.connect(lambda st: self._on_generated(worker, st))
        worker.signals.error.connect(lambda err: self._on_error(worker, err))
        self._active_workers.append(worker)
        self.thread_pool.start(worker)

    def _on_generated(self, worker: FunctionWorker, story: StoredStory) -> None:
        if worker in self._active_workers:
            self._active_workers.remove(worker)
        self._is_generating = False
        self.progress.hide()
        self._show_translation = False
        self._show_answer = False
        self.refresh()

    def _on_error(self, worker: FunctionWorker, err: str) -> None:
        if worker in self._active_workers:
            self._active_workers.remove(worker)
        self._is_generating = False
        self.progress.hide()
        self.sub_lbl.setText("Could not generate today's story.")
        QMessageBox.warning(self, "Stories", err)

    def _render_story(self, story: StoredStory) -> None:
        _clear_layout(self.body_layout)
        self.sub_lbl.setText(f"Date: <b>{story.story_date.strftime('%d/%m/%Y')}</b> &nbsp;·&nbsp; Level: <b>{story.cefr}</b>")

        card = _make_card_frame()
        cl = QVBoxLayout(card)
        cl.setSpacing(10)

        title = QLabel(f"<span style='font-size:20px;font-weight:bold;color:#2B1810;'>{story.title_de}</span>")
        title.setWordWrap(True)
        cl.addWidget(title)

        body_html = story.story_de.replace("\n", "<br>")
        story_lbl = QLabel(f"<div style='font-size:14px;line-height:1.55;color:#2B1810;'>{body_html}</div>")
        story_lbl.setWordWrap(True)
        cl.addWidget(story_lbl)

        btn_row = QHBoxLayout()
        listen_btn = QPushButton("🔊 Listen")
        story_audio_text = f"{story.title_de}. {story.story_de}"
        listen_btn.clicked.connect(lambda: self._on_listen(story_audio_text))
        btn_row.addWidget(listen_btn)
        self.tts.prefetch([story_audio_text])

        trans_btn = QPushButton("Hide English" if self._show_translation else "Show English Translation")
        trans_btn.clicked.connect(self._toggle_translation)
        btn_row.addWidget(trans_btn)
        btn_row.addStretch(1)
        cl.addLayout(btn_row)

        if self._show_translation:
            en_box = QFrame()
            en_box.setObjectName("exampleBox")
            en_lay = QVBoxLayout(en_box)
            en_html = story.story_en.replace("\n", "<br>")
            en_lbl = QLabel(f"<b>{story.title_en}</b><br><br>{en_html}")
            en_lbl.setWordWrap(True)
            en_lay.addWidget(en_lbl)
            cl.addWidget(en_box)

        if story.vocab_highlights:
            vocab_lines = [
                f"• <b>{item.german}</b> — {item.english}"
                for item in story.vocab_highlights
            ]
            vocab_lbl = QLabel("<b>Key Words:</b><br>" + "<br>".join(vocab_lines))
            vocab_lbl.setWordWrap(True)
            vocab_lbl.setStyleSheet("color:#5C3824;")
            cl.addWidget(vocab_lbl)

        if story.difficult_words:
            diff_box = QFrame()
            diff_box.setObjectName("exampleBox")
            diff_lay = QVBoxLayout(diff_box)
            diff_lines = [
                f"• <b>{item.german}</b> — {item.english}"
                for item in story.difficult_words
            ]
            diff_lbl = QLabel("<b>Difficult Words & Meanings:</b><br>" + "<br>".join(diff_lines))
            diff_lbl.setWordWrap(True)
            diff_lay.addWidget(diff_lbl)
            cl.addWidget(diff_box)

        if story.grammar_notes:
            gram_card = _make_card_frame()
            gram_lay = QVBoxLayout(gram_card)
            gram_lay.setSpacing(6)
            gram_lay.addWidget(QLabel("<b>Grammar Explained:</b>"))
            for gp in story.grammar_notes:
                gp_lbl = QLabel(
                    f"<b>{gp.pattern}</b><br>"
                    f"<span style='color:#6E4730;'><i>“{gp.example_from_story}”</i></span><br>"
                    f"{gp.explanation}"
                )
                gp_lbl.setWordWrap(True)
                gram_lay.addWidget(gp_lbl)
            self.body_layout.addWidget(card)
            self.body_layout.addWidget(gram_card)
        else:
            self.body_layout.addWidget(card)

        q_box = QFrame()
        q_box.setObjectName("statCard")
        q_lay = QVBoxLayout(q_box)
        q_lbl = QLabel(f"<b>Quick Check:</b> {story.question}")
        q_lbl.setWordWrap(True)
        q_lay.addWidget(q_lbl)
        ans_btn = QPushButton("Hide Answer" if self._show_answer else "Show Answer")
        ans_btn.clicked.connect(self._toggle_answer)
        q_lay.addWidget(ans_btn)
        if self._show_answer:
            ans_lbl = QLabel(f"<i>{story.answer}</i>")
            ans_lbl.setWordWrap(True)
            q_lay.addWidget(ans_lbl)
        self.body_layout.addWidget(q_box)

    def _toggle_translation(self) -> None:
        self._show_translation = not self._show_translation
        if self._current_story:
            self._render_story(self._current_story)

    def _toggle_answer(self) -> None:
        self._show_answer = not self._show_answer
        if self._current_story:
            self._render_story(self._current_story)

    def _on_listen(self, text: str) -> None:
        def _cb(ok: bool, msg: str) -> None:
            self.tts_status_lbl.setText(msg)
            self.tts_status_lbl.show()
            self.tts_status_lbl.setStyleSheet("color:#475569;" if ok else "color:#b45309;")

        ok, msg = self.tts.speak(text, "Natural German neural voice (de-DE-KatjaNeural).", on_status=_cb)
        if ok:
            self.audio_bar.show()
        _cb(ok, msg)


class RecapPage(QWidget):
    """Day 1 Learn Mode; Days 2-3 Flashcards from local DB only."""

    def __init__(self, config: AppConfig, db_path: Path, on_data_changed: Callable[[], None]) -> None:
        super().__init__()
        self.config = config
        self.db_path = db_path
        self.on_data_changed = on_data_changed
        self._words: list[VocabWord] = []
        self._idx = 0
        self._flipped = False
        self._done = False

        root = QVBoxLayout(self)
        root.addWidget(_make_page_header("<h2>Daily Recap</h2>", "pixel_recap.png"))
        self.sub_lbl = QLabel()
        self.sub_lbl.setWordWrap(True)
        root.addWidget(self.sub_lbl)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.body_widget = QWidget()
        self.body_layout = QVBoxLayout(self.body_widget)
        self.body_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll.setWidget(self.body_widget)
        root.addWidget(scroll, 1)

    def refresh(self) -> None:
        db_settings = get_all_settings(self.db_path)
        today = get_today(self.config.timezone, self.config.app_today)
        every_days = int(db_settings.get("new_set_every_days", self.config.new_set_every_days))
        latest_set = get_latest_set(self.db_path)

        _clear_layout(self.body_layout)
        if latest_set is None:
            self.sub_lbl.setText("No vocabulary set yet. Go to Today to generate your first set.")
            return

        schedule = get_schedule_state(latest_set, today, every_days)
        self._words = get_words_for_set(self.db_path, latest_set.id)

        if schedule.day_number <= 1:
            self.sub_lbl.setText(
                f"<b>Day 1 — Learn Mode</b> ({latest_set.cefr} · {latest_set.theme}). "
                "Tomorrow this switches to flashcards."
            )
            for w in self._words:
                card = _make_card_frame()
                cl = QVBoxLayout(card)
                title = f"{w.article} {w.lemma}" if w.article else w.lemma
                cl.addWidget(QLabel(f"<b>{title}</b> — <i>{w.english}</i>"))
                cl.addWidget(QLabel(f"Pronunciation: <code>{w.pronunciation_hint}</code>"))
                ex = QLabel(f"<b>German:</b> {w.example_de}<br><b>English:</b> {w.example_en}")
                ex.setWordWrap(True)
                cl.addWidget(ex)
                hk = QLabel(f"💡 {w.memory_hook}")
                hk.setWordWrap(True)
                cl.addWidget(hk)
                self.body_layout.addWidget(card)
            return

        self.sub_lbl.setText(
            f"<b>Day {schedule.day_number} — Flashcards</b> ({latest_set.cefr} · 0 API calls)"
        )
        self._render_flashcard()

    def _render_flashcard(self) -> None:
        _clear_layout(self.body_layout)
        if not self._words:
            self.body_layout.addWidget(QLabel("No words in current set."))
            return

        if self._done:
            self.body_layout.addWidget(QLabel("<b>You reviewed all flashcards in this set!</b>"))
            again_btn = QPushButton("Review again")
            again_btn.clicked.connect(self._reset_deck)
            self.body_layout.addWidget(again_btn)
            return

        w = self._words[self._idx % len(self._words)]
        self.body_layout.addWidget(QLabel(f"Card {self._idx + 1} of {len(self._words)}"))

        card = _make_card_frame()
        cl = QVBoxLayout(card)
        front = f"{w.article} {w.lemma}" if w.article else w.lemma
        cl.addWidget(QLabel(f"<h3>{front}</h3>"))
        cl.addWidget(QLabel(f"Pronunciation: <code>{w.pronunciation_hint}</code>"))

        if not self._flipped:
            flip_btn = QPushButton("🔄 Flip card")
            flip_btn.clicked.connect(self._on_flip)
            cl.addWidget(flip_btn)
        else:
            cl.addWidget(QLabel(f"<b>English:</b> {w.english}"))
            if w.plural and w.plural not in {"-", "—"}:
                cl.addWidget(QLabel(f"<b>Plural:</b> die {w.plural}"))
            ex = QLabel(f"<b>German:</b> <i>{w.example_de}</i><br><b>English:</b> {w.example_en}")
            ex.setWordWrap(True)
            cl.addWidget(ex)
            hk = QLabel(f"💡 {w.memory_hook}")
            hk.setWordWrap(True)
            cl.addWidget(hk)

            row = QHBoxLayout()
            knew_btn = QPushButton("✅ I knew it")
            knew_btn.clicked.connect(lambda: self._on_mark(w.id, True))
            didnt_btn = QPushButton("❌ I didn't")
            didnt_btn.clicked.connect(lambda: self._on_mark(w.id, False))
            row.addWidget(knew_btn)
            row.addWidget(didnt_btn)
            cl.addLayout(row)

        self.body_layout.addWidget(card)

    def _on_flip(self) -> None:
        self._flipped = True
        self._render_flashcard()

    def _on_mark(self, word_id: int, knew: bool) -> None:
        today = get_today(self.config.timezone, self.config.app_today)
        apply_review_result(self.db_path, word_id, correct=knew, today=today)
        if self._idx + 1 >= len(self._words):
            self._done = True
        else:
            self._idx += 1
            self._flipped = False
        self._render_flashcard()
        self.on_data_changed()

    def _reset_deck(self) -> None:
        self._idx = 0
        self._flipped = False
        self._done = False
        self._render_flashcard()


class TestPage(QWidget):
    """Local ~10-question mixed quiz with tolerant grading."""

    def __init__(self, config: AppConfig, db_path: Path, on_data_changed: Callable[[], None]) -> None:
        super().__init__()
        self.config = config
        self.db_path = db_path
        self.on_data_changed = on_data_changed
        self._questions: list[QuizQuestion] = []
        self._inputs: list[tuple[QuizQuestion, object]] = []

        root = QVBoxLayout(self)
        hdr = QHBoxLayout()
        hdr.addWidget(_make_page_header("<h2>Daily Test</h2>", "pixel_test.png"))
        hdr.addStretch(1)
        self.new_quiz_btn = QPushButton("Generate Fresh Quiz")
        self.new_quiz_btn.clicked.connect(self._build_new_quiz)
        hdr.addWidget(self.new_quiz_btn)
        root.addLayout(hdr)

        root.addWidget(QLabel("Local quiz mixing your current set + up to 5 due review words (0 API calls)."))

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.body_widget = QWidget()
        self.body_layout = QVBoxLayout(self.body_widget)
        self.body_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll.setWidget(self.body_widget)
        root.addWidget(scroll, 1)

    def refresh(self) -> None:
        if not self._questions:
            self._build_new_quiz()

    def _build_new_quiz(self) -> None:
        _clear_layout(self.body_layout)
        self._inputs = []
        latest_set = get_latest_set(self.db_path)
        if latest_set is None:
            self._questions = []
            self.body_layout.addWidget(QLabel("No vocabulary set yet. Go to Today to generate your first set."))
            return

        today = get_today(self.config.timezone, self.config.app_today)
        current_words = get_words_for_set(self.db_path, latest_set.id)
        due_words = get_due_words(self.db_path, today=today, exclude_set_id=latest_set.id, limit=5)
        self._questions = build_quiz(current_words, due_words, target_count=10)

        if not self._questions:
            self.body_layout.addWidget(QLabel("Not enough words to build a quiz yet."))
            return

        for i, q in enumerate(self._questions):
            card = _make_card_frame()
            cl = QVBoxLayout(card)
            prompt_lbl = QLabel(f"<b>Q{i + 1}.</b> {q.prompt.replace('**', '')}")
            prompt_lbl.setWordWrap(True)
            cl.addWidget(prompt_lbl)
            if q.hint:
                cl.addWidget(QLabel(f"<i>{q.hint}</i>"))

            if q.choices:
                group = QButtonGroup(card)
                row = QHBoxLayout()
                for idx, ch in enumerate(q.choices):
                    rb = QRadioButton(ch)
                    if idx == 0:
                        rb.setChecked(True)
                    group.addButton(rb)
                    row.addWidget(rb)
                row.addStretch(1)
                cl.addLayout(row)
                self._inputs.append((q, group))
            else:
                edit = QLineEdit()
                edit.setPlaceholderText("Type your answer...")
                cl.addWidget(edit)
                self._inputs.append((q, edit))

            self.body_layout.addWidget(card)

        submit_btn = QPushButton("Submit Test")
        submit_btn.setObjectName("primaryBtn")
        submit_btn.clicked.connect(self._on_submit)
        self.body_layout.addWidget(submit_btn)

    def _on_submit(self) -> None:
        today = get_today(self.config.timezone, self.config.app_today)
        graded: list[tuple[QuizQuestion, str, object]] = []

        for q, widget in self._inputs:
            if isinstance(widget, QButtonGroup):
                btn = widget.checkedButton()
                ans = btn.text() if btn else ""
            elif isinstance(widget, QLineEdit):
                ans = widget.text()
            else:
                ans = ""
            res = evaluate_answer(ans, q.expected_answers, q.display_answer)
            record_quiz_attempt(
                self.db_path,
                word_id=q.word_id,
                question_type=q.question_type,
                correct=res.correct,
                session_date=today,
            )
            apply_review_result(self.db_path, q.word_id, correct=res.correct, today=today)
            graded.append((q, ans, res))

        _clear_layout(self.body_layout)
        score = sum(1 for _, _, r in graded if r.correct)
        score_lbl = QLabel(f"<h3>Score: {score} / {len(graded)}</h3>")
        self.body_layout.addWidget(score_lbl)

        for i, (q, ans, res) in enumerate(graded):
            icon = "✅" if res.correct else "❌"
            card = _make_card_frame()
            cl = QVBoxLayout(card)
            lbl = QLabel(
                f"{icon} <b>Q{i + 1}.</b> {q.prompt.replace('**', '')}<br>"
                f"Your answer: <code>{ans or '(blank)'}</code> · Correct: <b>{q.display_answer}</b>"
            )
            lbl.setWordWrap(True)
            cl.addWidget(lbl)
            if res.note:
                note_lbl = QLabel(f"<i>{res.note}</i>")
                note_lbl.setStyleSheet("color:#0369a1;")
                note_lbl.setWordWrap(True)
                cl.addWidget(note_lbl)
            self.body_layout.addWidget(card)

        self.on_data_changed()


class HistoryPage(QWidget):
    """Past sets, per-word accuracy, missed words, streak, and total learned."""

    def __init__(self, config: AppConfig, db_path: Path) -> None:
        super().__init__()
        self.config = config
        self.db_path = db_path

        root = QVBoxLayout(self)
        root.addWidget(_make_page_header("<h2>Learning History</h2>", "pixel_history.png"))
        self.metrics_lbl = QLabel()
        root.addWidget(self.metrics_lbl)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.body_widget = QWidget()
        self.body_layout = QVBoxLayout(self.body_widget)
        self.body_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll.setWidget(self.body_widget)
        root.addWidget(scroll, 1)

    def refresh(self) -> None:
        today = get_today(self.config.timezone, self.config.app_today)
        all_sets = get_all_sets(self.db_path)
        all_words = get_all_words(self.db_path)
        stats = get_word_accuracy_stats(self.db_path)
        session_dates = get_quiz_session_dates(self.db_path)

        total_att = sum(s["quiz_attempts"] for s in stats)
        total_cor = sum(s["quiz_correct"] for s in stats)
        acc_str = f"{(total_cor / total_att * 100):.0f}%" if total_att else "—"

        date_set = set(session_dates)
        cursor = today if today in date_set else today - timedelta(days=1)
        streak = 0
        while cursor in date_set:
            streak += 1
            cursor -= timedelta(days=1)

        self.metrics_lbl.setText(
            f"<b>Total Words Learned:</b> {len(all_words)} &nbsp;|&nbsp; "
            f"<b>Daily Quiz Streak:</b> {streak} day(s) &nbsp;|&nbsp; "
            f"<b>Overall Accuracy:</b> {acc_str}"
        )

        _clear_layout(self.body_layout)
        missed = [
            s for s in stats
            if s["quiz_attempts"] > 0 and (s["quiz_correct"] / s["quiz_attempts"]) < 0.6
        ]
        if missed:
            self.body_layout.addWidget(QLabel("<h3>Words You Keep Missing</h3>"))
            for m in missed:
                pct = int(m["quiz_correct"] / m["quiz_attempts"] * 100)
                label = f"{m['article']} {m['lemma']}" if m["article"] else m["lemma"]
                self.body_layout.addWidget(
                    QLabel(f"• <b>{label}</b> ({m['english']}) — {pct}% ({m['quiz_correct']}/{m['quiz_attempts']}), Box {m['box']}")
                )

        self.body_layout.addWidget(QLabel("<h3>Past Sets</h3>"))
        if not all_sets:
            self.body_layout.addWidget(QLabel("No sets generated yet."))
            return

        stats_by_id = {s["id"]: s for s in stats}
        first_start = all_sets[-1].start_date
        for s in all_sets:
            day_num = max(1, (s.start_date - first_start).days + 1)
            date_str = s.start_date.strftime("%d/%m/%Y")
            card = _make_card_frame()
            cl = QVBoxLayout(card)
            cl.setSpacing(6)
            header_bar = QHBoxLayout()
            header_bar.setContentsMargins(0, 0, 0, 4)
            header_bar.setSpacing(12)

            day_lbl = QLabel(
                f"<span style='font-size:15px;font-weight:bold;color:#3B2314;'>Day {day_num}</span>"
                f" &nbsp;&nbsp;<span style='font-size:12px;color:#8B6B4E;'>{date_str}</span>"
            )
            day_lbl.setStyleSheet("background:transparent;border:none;")
            header_bar.addWidget(day_lbl)

            header_bar.addStretch(1)

            meta_lbl = QLabel(f"{s.cefr}  ·  {s.theme.capitalize()}")
            meta_lbl.setStyleSheet(
                "background:transparent;border:none;color:#6E4730;font-weight:bold;font-size:12px;"
            )
            header_bar.addWidget(meta_lbl)
            cl.addLayout(header_bar)

            divider = QFrame()
            divider.setFrameShape(QFrame.Shape.HLine)
            divider.setStyleSheet("background:#E2D1BE;max-height:1px;border:none;margin:0 0 6px 0;")
            cl.addWidget(divider)
            for w in get_words_for_set(self.db_path, s.id):
                row = stats_by_id.get(w.id, {})
                att = row.get("quiz_attempts", 0)
                cor = row.get("quiz_correct", 0)
                w_acc = f"{int(cor / att * 100)}% ({cor}/{att})" if att else "Not tested yet"
                label = f"{w.article} {w.lemma}" if w.article else w.lemma
                cl.addWidget(QLabel(f"• <b>{label}</b> — {w.english} | Accuracy: {w_acc} | Box {row.get('box', 1)} | {w.status}"))
            self.body_layout.addWidget(card)


class SettingsPage(QWidget):
    """Plain-English settings for daily study, difficulty level, topics, key, and exports."""

    def __init__(
        self,
        config: AppConfig,
        db_path: Path,
        on_settings_saved: Callable[[], None],
        on_check_updates: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__()
        self.config = config
        self.db_path = db_path
        self.on_settings_saved = on_settings_saved
        self.on_check_updates = on_check_updates

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(20, 16, 20, 20)
        root.setSpacing(12)
        scroll.setWidget(content)
        outer.addWidget(scroll)

        root.addWidget(_make_page_header("<h2>Settings & Exports</h2>", "pixel_settings.png"))

        form = QFormLayout()
        form.setSpacing(10)

        self.language_combo = QComboBox()
        self.language_combo.addItems(list(SUPPORTED_LANGUAGES))
        form.addRow("Language:", self.language_combo)

        lang_note = QLabel(
            "<i><b>Note:</b> Once today's words and story are loaded, changing the language "
            "will take effect starting <b>tomorrow</b> (so your daily API requests aren't exhausted).</i>"
        )
        lang_note.setWordWrap(True)
        lang_note.setStyleSheet("color:#8B4513;font-size:11px;")
        form.addRow("", lang_note)

        self.wps_spin = QSpinBox()
        self.wps_spin.setRange(1, 20)
        form.addRow("New words per day:", self.wps_spin)

        self.days_spin = QSpinBox()
        self.days_spin.setRange(1, 30)
        form.addRow("Days between new words:", self.days_spin)

        self.level_combo = QComboBox()
        for value, label in LEVEL_MODE_OPTIONS:
            self.level_combo.addItem(label, value)
        form.addRow("Difficulty Level:", self.level_combo)

        # Searchable dropdown for 90+ built-in topics & sub-topics
        self.theme_combo = QComboBox()
        self.theme_combo.setEditable(True)
        self.theme_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.theme_combo.addItem("Automatic (rotate everyday topics)", "")
        all_themes = get_all_unique_themes()
        display_themes = [t[:1].upper() + t[1:] for t in all_themes]
        for raw_name, disp_name in zip(all_themes, display_themes):
            self.theme_combo.addItem(disp_name, raw_name)
        completer = QCompleter(display_themes, self.theme_combo)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.theme_combo.setCompleter(completer)
        self.theme_combo.lineEdit().setPlaceholderText("Type to search topics, or leave Automatic...")
        form.addRow("Topic / Theme:", self.theme_combo)

        topic_note = QLabel(
            f"<i>Search & pick from {len(all_themes)} everyday topics and sub-topics, "
            "or leave on <b>Automatic</b> to rotate naturally.</i>"
        )
        topic_note.setWordWrap(True)
        topic_note.setStyleSheet("color:#6E4730;font-size:11px;")
        form.addRow("", topic_note)

        self.close_to_tray_cb = QCheckBox("Keep running in the taskbar tray when I close the window")
        form.addRow("", self.close_to_tray_cb)

        self.reminder_enabled_cb = QCheckBox("Send me a daily study reminder notification")
        form.addRow("", self.reminder_enabled_cb)

        self.reminder_time_edit = QTimeEdit()
        self.reminder_time_edit.setDisplayFormat("HH:mm")
        form.addRow("Daily reminder time:", self.reminder_time_edit)

        self.autostart_cb = QCheckBox("Open the Wortschatz window automatically when I log in")
        form.addRow("", self.autostart_cb)

        autostart_note = QLabel(
            "<i>Even if this box is unticked, Wortschatz schedules a quiet background update "
            "after midnight (00:00) so your fresh words and story are ready without auto-opening the window.</i>"
        )
        autostart_note.setWordWrap(True)
        autostart_note.setStyleSheet("color:#6E4730;font-size:11px;")
        form.addRow("", autostart_note)

        root.addLayout(form)

        save_row = QHBoxLayout()
        save_btn = QPushButton("Save Settings")
        save_btn.setObjectName("primaryBtn")
        save_btn.clicked.connect(self._on_save)
        save_row.addWidget(save_btn)
        save_row.addStretch(1)
        root.addLayout(save_row)

        # Plain-English API Key card
        key_card = _make_card_frame()
        key_lay = QVBoxLayout(key_card)
        key_lay.setSpacing(6)
        key_lay.addWidget(QLabel("<b>Your Personal Gemini Key</b> <span style='color:#6E4730;'>(saved privately on this PC)</span>"))
        key_row = QHBoxLayout()
        self.api_key_edit = QLineEdit()
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_edit.setPlaceholderText("Paste your Gemini key here to save or replace it")
        key_row.addWidget(self.api_key_edit)
        save_key_btn = QPushButton("Save Key")
        save_key_btn.clicked.connect(self._on_save_key)
        clear_key_btn = QPushButton("Clear Key")
        clear_key_btn.clicked.connect(self._on_clear_key)
        key_row.addWidget(save_key_btn)
        key_row.addWidget(clear_key_btn)
        key_lay.addLayout(key_row)

        key_help = QLabel(
            "<b>What is this?</b> It connects Wortschatz to Google's free Gemini AI so it can create "
            "your daily words and stories.<br>"
            "<b>When to change it:</b> You only need to update this if your key stops working, was deleted, "
            "or you want to switch Google accounts.<br>"
            "<b>How to get a new one:</b> Visit <a href='https://aistudio.google.com/'>Google AI Studio</a>, "
            "sign in, click <b>Get API key → Create API key</b>, paste it above, and click <b>Save Key</b>.<br>"
            "<b>Privacy:</b> Stored encrypted inside your computer's built-in password vault — nobody else can see it."
        )
        key_help.setOpenExternalLinks(True)
        key_help.setWordWrap(True)
        key_help.setStyleSheet("color:#5C3824;font-size:12px;")
        key_lay.addWidget(key_help)
        root.addWidget(key_card)

        # Plain-English Export card
        exp_card = _make_card_frame()
        exp_lay = QVBoxLayout(exp_card)
        exp_lay.setSpacing(6)
        exp_lay.addWidget(QLabel("<b>Save & Export Your Word List</b>"))
        exp_row = QHBoxLayout()
        csv_btn = QPushButton("⬇ Save as Spreadsheet (CSV)")
        csv_btn.clicked.connect(self._on_export_csv)
        anki_btn = QPushButton("⬇ Save for Anki Flashcards (TSV)")
        anki_btn.clicked.connect(self._on_export_anki)
        exp_row.addWidget(csv_btn)
        exp_row.addWidget(anki_btn)
        exp_row.addStretch(1)
        exp_lay.addLayout(exp_row)

        exp_help = QLabel(
            "• <b>Spreadsheet (CSV):</b> Opens in Microsoft Excel or Google Sheets. "
            "Great if you want to print your vocabulary, search it, or share it as a table.<br>"
            "• <b>Anki Flashcards (TSV):</b> Made for the free <b>Anki</b> study app on phone or computer. "
            "Open Anki, click <b>File → Import</b>, and pick this file to turn your words into Anki flashcards."
        )
        exp_help.setWordWrap(True)
        exp_help.setStyleSheet("color:#5C3824;font-size:12px;")
        exp_lay.addWidget(exp_help)
        root.addWidget(exp_card)

        # Updates card
        from core.updater import APP_VERSION
        upd_card = _make_card_frame()
        upd_lay = QHBoxLayout(upd_card)
        upd_lay.addWidget(
            QLabel(
                f"<b>App Version:</b> v{APP_VERSION} &nbsp;·&nbsp; "
                "<span style='color:#6E4730;'>Updating keeps all your progress and saved key.</span>"
            ),
            1,
        )
        if self.on_check_updates is not None:
            upd_btn = QPushButton("Check for Updates")
            upd_btn.clicked.connect(self.on_check_updates)
            upd_lay.addWidget(upd_btn)
        root.addWidget(upd_card)

        root.addStretch(1)

    def refresh(self) -> None:
        s = get_all_settings(self.db_path)
        saved_lang = s.get("language", "German")
        l_idx = self.language_combo.findText(saved_lang)
        self.language_combo.setCurrentIndex(max(0, l_idx))
        self.wps_spin.setValue(int(s.get("words_per_set", self.config.words_per_set)))
        self.days_spin.setValue(int(s.get("new_set_every_days", self.config.new_set_every_days)))

        saved_lvl = s.get("manual_level", "auto_a2_b1")
        idx = self.level_combo.findData(saved_lvl)
        if idx < 0:
            # Handle older saved values cleanly
            idx = self.level_combo.findData("auto_a2_b1")
        self.level_combo.setCurrentIndex(max(0, idx))

        saved_theme = s.get("theme_override", "")
        if saved_theme:
            t_idx = self.theme_combo.findData(saved_theme)
            if t_idx >= 0:
                self.theme_combo.setCurrentIndex(t_idx)
            else:
                self.theme_combo.setEditText(saved_theme)
        else:
            self.theme_combo.setCurrentIndex(0)

        self.close_to_tray_cb.setChecked(s.get("close_to_tray", "1") == "1")
        self.reminder_enabled_cb.setChecked(s.get("daily_reminder_enabled", "1") == "1")
        t_str = s.get("daily_reminder_time", "19:00")
        parts = t_str.split(":")
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            self.reminder_time_edit.setTime(QTime(int(parts[0]), int(parts[1])))
        self.autostart_cb.setChecked(is_autostart_enabled())

    def _on_save(self) -> None:
        old_s = get_all_settings(self.db_path)
        old_lang = old_s.get("language", "German")
        new_lang = self.language_combo.currentText()
        set_setting(self.db_path, "language", new_lang)

        # If today's content isn't loaded yet, apply immediately; otherwise defer to tomorrow
        today = get_today(self.config.timezone, self.config.app_today)
        latest_set = get_latest_set(self.db_path)
        has_today_content = latest_set is not None and latest_set.start_date == today
        lang_deferred = False
        if not has_today_content:
            set_setting(self.db_path, "active_language", new_lang)
        elif new_lang != old_s.get("active_language", old_lang):
            lang_deferred = True

        set_setting(self.db_path, "words_per_set", str(self.wps_spin.value()))
        set_setting(self.db_path, "new_set_every_days", str(self.days_spin.value()))

        lvl_value = self.level_combo.currentData()
        if lvl_value:
            set_setting(self.db_path, "manual_level", str(lvl_value))
        else:
            delete_setting(self.db_path, "manual_level")

        current_text = self.theme_combo.currentText().strip()
        if not current_text or current_text.startswith("Automatic"):
            delete_setting(self.db_path, "theme_override")
        else:
            set_setting(self.db_path, "theme_override", current_text)

        set_setting(self.db_path, "close_to_tray", "1" if self.close_to_tray_cb.isChecked() else "0")
        set_setting(self.db_path, "daily_reminder_enabled", "1" if self.reminder_enabled_cb.isChecked() else "0")
        set_setting(self.db_path, "daily_reminder_time", self.reminder_time_edit.time().toString("HH:mm"))
        set_autostart(self.autostart_cb.isChecked())

        self.on_settings_saved()
        if lang_deferred:
            QMessageBox.information(
                self,
                "Settings Saved",
                f"Settings saved!\n\nToday's content is already loaded, so switching to "
                f"{new_lang} will take effect starting tomorrow (to protect your daily API limit).",
            )
        else:
            QMessageBox.information(self, "Settings", "Your settings have been saved!")

    def _on_save_key(self) -> None:
        key = self.api_key_edit.text().strip()
        if not key:
            QMessageBox.warning(self, "Gemini Key", "Please paste a valid key first.")
            return
        if set_api_key(key):
            self.api_key_edit.clear()
            self.on_settings_saved()
            QMessageBox.information(self, "Gemini Key", "Saved privately in Windows' password vault.")
        else:
            QMessageBox.warning(self, "Gemini Key", "Could not save your key. Please try again.")

    def _on_clear_key(self) -> None:
        clear_api_key()
        self.on_settings_saved()
        QMessageBox.information(self, "Gemini Key", "Your saved key has been removed.")

    def _on_export_csv(self) -> None:
        words = get_all_words(self.db_path)
        if not words:
            QMessageBox.information(self, "Export", "Learn your first set of words before exporting.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save Spreadsheet (CSV)", "wortschatz_vocabulary.csv", "CSV Files (*.csv)")
        if path:
            sets_by_id: dict[int, VocabSet] = {s.id: s for s in get_all_sets(self.db_path)}
            Path(path).write_text(export_csv(words, sets_by_id), encoding="utf-8")
            QMessageBox.information(self, "Export", f"Saved spreadsheet to:\n{path}")

    def _on_export_anki(self) -> None:
        words = get_all_words(self.db_path)
        if not words:
            QMessageBox.information(self, "Export", "Learn your first set of words before exporting.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save Anki Flashcards (TSV)", "wortschatz_anki.tsv", "TSV Files (*.tsv *.txt)")
        if path:
            Path(path).write_text(export_anki_tsv(words), encoding="utf-8")
            QMessageBox.information(self, "Export", f"Saved Anki file to:\n{path}")
