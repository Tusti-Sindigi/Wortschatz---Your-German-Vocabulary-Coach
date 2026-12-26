"""German pronunciation helper: uses native offline de-DE voice if installed,
otherwise synthesizes natural neural German speech via edge-tts (de-DE-KatjaNeural)
and plays it with QtMultimedia. Never falls back to an English voice.
"""

from __future__ import annotations

import asyncio
import hashlib
import tempfile
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QLocale, QObject, Qt, QThreadPool, QUrl, Signal
from PySide6.QtTextToSpeech import QTextToSpeech, QVoice
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSlider

from ui.workers import FunctionWorker


DEFAULT_NEURAL_VOICE = "de-DE-KatjaNeural"

NEURAL_VOICES: dict[str, str] = {
    "German": "de-DE-KatjaNeural",
    "French": "fr-FR-DeniseNeural",
    "Spanish": "es-ES-ElviraNeural",
}

QT_LANGUAGE_MAP: dict[str, QLocale.Language] = {
    "German": QLocale.Language.German,
    "French": QLocale.Language.French,
    "Spanish": QLocale.Language.Spanish,
}


def _synthesize_edge_tts(text: str, out_path: Path, voice: str = DEFAULT_NEURAL_VOICE) -> str:
    """Generate an MP3 file using edge-tts in a worker thread."""
    import edge_tts

    async def _run() -> None:
        communicate = edge_tts.Communicate(text, voice=voice, rate="-8%")
        await communicate.save(str(out_path))

    asyncio.run(_run())
    return str(out_path)


class GermanSpeechHelper(QObject):
    """Plays authentic German pronunciation (offline de-DE or edge-tts neural voice)."""

    status_changed = Signal(bool, str)
    position_changed = Signal(int)   # milliseconds
    duration_changed = Signal(int)   # milliseconds
    playing_changed = Signal(bool)

    def __init__(self, language: str = "German") -> None:
        super().__init__()
        self._language = language if language in NEURAL_VOICES else "German"
        self._tts: Optional[QTextToSpeech] = None
        self._tts_checked = False
        self._german_voice: Optional[QVoice] = None
        self._player = None
        self._audio_output = None
        self._cache_dir = Path(tempfile.gettempdir()) / "wortschatz_tts_cache"
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        self._thread_pool = QThreadPool.globalInstance()
        self._active_workers: list[FunctionWorker] = []

    def _ensure_tts_init(self) -> None:
        """Lazily initialize QtTextToSpeech only when audio is actually requested."""
        if self._tts_checked:
            return
        self._tts_checked = True
        try:
            tts = QTextToSpeech()
            if tts.state() != QTextToSpeech.State.Error:
                self._tts = tts
                self._german_voice = self._find_voice_for_language(tts, self._language)
        except Exception:
            self._tts = None

    def set_language(self, language: str) -> None:
        """Switch active TTS language (German, French, or Spanish)."""
        lang = language if language in NEURAL_VOICES else "German"
        if lang != self._language:
            self._language = lang
            self._german_voice = (
                self._find_voice_for_language(self._tts, lang) if self._tts is not None else None
            )

    @staticmethod
    def _find_voice_for_language(tts: QTextToSpeech, language: str) -> Optional[QVoice]:
        qt_lang = QT_LANGUAGE_MAP.get(language, QLocale.Language.German)
        tts.setLocale(QLocale(qt_lang))
        for v in tts.availableVoices():
            if v.locale().language() == qt_lang:
                return v
        return None

    def _neural_voice(self) -> str:
        return NEURAL_VOICES.get(self._language, DEFAULT_NEURAL_VOICE)

    @staticmethod
    def _find_german_voice(tts: QTextToSpeech) -> Optional[QVoice]:
        return GermanSpeechHelper._find_voice_for_language(tts, "German")

    def has_german_voice(self) -> bool:
        if self._tts is None:
            return False
        if self._german_voice is None:
            self._german_voice = self._find_german_voice(self._tts)
        return self._german_voice is not None

    def _ensure_player(self) -> None:
        if self._player is not None:
            return
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

        self._audio_output = QAudioOutput()
        self._audio_output.setVolume(0.95)
        self._player = QMediaPlayer()
        self._player.setAudioOutput(self._audio_output)
        self._player.positionChanged.connect(lambda pos: self.position_changed.emit(int(pos)))
        self._player.durationChanged.connect(lambda dur: self.duration_changed.emit(int(dur)))
        self._player.playbackStateChanged.connect(
            lambda st: self.playing_changed.emit(st == QMediaPlayer.PlaybackState.PlayingState)
        )

    def _play_mp3(self, mp3_path: str) -> None:
        self._ensure_player()
        assert self._player is not None
        self._player.stop()
        self._player.setSource(QUrl.fromLocalFile(mp3_path))
        self._player.play()

    def stop(self) -> None:
        """Stop all currently playing audio immediately."""
        if self._tts is not None:
            try:
                self._tts.stop()
            except Exception:
                pass
        if self._player is not None:
            try:
                self._player.stop()
            except Exception:
                pass
        self.playing_changed.emit(False)

    def toggle_play_pause(self) -> None:
        """Pause if playing, or resume if paused."""
        if self._player is None:
            return
        from PySide6.QtMultimedia import QMediaPlayer

        if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._player.pause()
        else:
            self._player.play()

    def seek_ms(self, position_ms: int) -> None:
        """Seek audio playback to an absolute position in milliseconds."""
        if self._player is None:
            return
        dur = int(self._player.duration())
        clamped = max(0, min(position_ms, dur)) if dur > 0 else max(0, position_ms)
        self._player.setPosition(clamped)

    def skip_ms(self, delta_ms: int) -> None:
        """Skip audio backward/forward by `delta_ms` milliseconds."""
        if self._player is None:
            return
        self.seek_ms(int(self._player.position()) + delta_ms)

    def _cache_path_for(self, text: str) -> Path:
        voice = self._neural_voice()
        cache_key = hashlib.sha1(f"{voice}:{text}".encode("utf-8")).hexdigest()
        return self._cache_dir / f"{cache_key}.mp3"

    def prefetch(self, texts: list[str]) -> None:
        """Silently pre-download and cache MP3s in the background so Listen plays instantly."""
        if self._tts is not None and self.has_german_voice():
            return  # Offline Windows voice is already instant
        missing = [t for t in texts if t.strip() and not self._cache_path_for(t).exists()]
        if not missing:
            return

        voice = self._neural_voice()

        def _batch_download() -> None:
            import edge_tts

            async def _run_all() -> None:
                async def _one(txt: str) -> None:
                    out = self._cache_path_for(txt)
                    if out.exists() and out.stat().st_size > 0:
                        return
                    try:
                        communicate = edge_tts.Communicate(txt, voice=voice, rate="-8%")
                        await communicate.save(str(out))
                    except Exception:
                        pass

                await asyncio.gather(*(_one(t) for t in missing))

            asyncio.run(_run_all())

        worker = FunctionWorker(_batch_download)
        worker.signals.finished.connect(
            lambda _: self._active_workers.remove(worker) if worker in self._active_workers else None
        )
        worker.signals.error.connect(
            lambda _: self._active_workers.remove(worker) if worker in self._active_workers else None
        )
        self._active_workers.append(worker)
        self._thread_pool.start(worker)

    def speak(
        self,
        text: str,
        pronunciation_hint: str,
        on_status: Optional[Callable[[bool, str], None]] = None,
    ) -> tuple[bool, str]:
        """Speak text natively: offline Windows voice first, else edge-tts neural."""
        self._ensure_tts_init()
        # 1. Instant offline Windows voice if installed
        if self._tts is not None and self.has_german_voice() and self._german_voice is not None:
            try:
                self._tts.stop()
                self._tts.setLocale(self._german_voice.locale())
                self._tts.setVoice(self._german_voice)
                self._tts.setRate(-0.1)
                self._tts.say(text)
                msg = f"Playing with German voice ({self._german_voice.name()})..."
                if on_status:
                    on_status(True, msg)
                return True, msg
            except Exception:
                pass

        # 2. Natural neural voice via edge-tts (no Windows voice install needed)
        voice = self._neural_voice()
        mp3_path = self._cache_path_for(text)

        if mp3_path.exists() and mp3_path.stat().st_size > 0:
            try:
                self._play_mp3(str(mp3_path))
                msg = f"Playing natural {self._language} voice ({voice})..."
                if on_status:
                    on_status(True, msg)
                return True, msg
            except Exception as exc:
                msg = f"Audio playback error: {exc}. Pronunciation hint: {pronunciation_hint}"
                if on_status:
                    on_status(False, msg)
                return False, msg

        worker = FunctionWorker(_synthesize_edge_tts, text, mp3_path, voice)

        def _done(path: str) -> None:
            if worker in self._active_workers:
                self._active_workers.remove(worker)
            try:
                self._play_mp3(path)
                msg = f"Playing natural {self._language} voice ({voice})..."
                self.status_changed.emit(True, msg)
                if on_status:
                    on_status(True, msg)
            except Exception as exc:
                msg = f"Audio playback error: {exc}. Pronunciation hint: {pronunciation_hint}"
                self.status_changed.emit(False, msg)
                if on_status:
                    on_status(False, msg)

        def _err(err: str) -> None:
            if worker in self._active_workers:
                self._active_workers.remove(worker)
            msg = (
                f"Could not stream German audio ({err}). Check internet connection "
                f"or install German (Germany) voice in Windows Settings. "
                f"Pronunciation hint: {pronunciation_hint}"
            )
            self.status_changed.emit(False, msg)
            if on_status:
                on_status(False, msg)

        worker.signals.finished.connect(_done)
        worker.signals.error.connect(_err)
        self._active_workers.append(worker)
        self._thread_pool.start(worker)
        return True, "Loading natural German voice..."


def _fmt_ms(ms: int) -> str:
    secs = max(0, ms // 1000)
    return f"{secs // 60}:{secs % 60:02d}"


class AudioControlBar(QFrame):
    """Cozy brown media control bar with Pause/Play, -10s, +10s, Stop, and seek slider."""

    stopped = Signal()

    def __init__(self, tts: GermanSpeechHelper) -> None:
        super().__init__()
        self.tts = tts
        self._is_seeking = False
        self._duration_ms = 0

        self.setObjectName("statCard")
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 6, 8, 6)
        row.setSpacing(6)

        self.rew_btn = QPushButton("« 10s")
        self.rew_btn.clicked.connect(lambda: self.tts.skip_ms(-10_000))
        row.addWidget(self.rew_btn)

        self.play_btn = QPushButton("▶ Play")
        self.play_btn.clicked.connect(self.tts.toggle_play_pause)
        row.addWidget(self.play_btn)

        self.fwd_btn = QPushButton("10s »")
        self.fwd_btn.clicked.connect(lambda: self.tts.skip_ms(10_000))
        row.addWidget(self.fwd_btn)

        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setToolTip("Stop audio")
        self.stop_btn.clicked.connect(self._on_stop)
        row.addWidget(self.stop_btn)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 0)
        self.slider.setStyleSheet(
            "QSlider::groove:horizontal { background:#D5BEAA; height:8px; border-radius:4px; }"
            "QSlider::sub-page:horizontal { background:#8B4513; border-radius:4px; }"
            "QSlider::handle:horizontal { background:#3B2314; border:2px solid #F4EBE0; width:14px; margin:-4px 0; border-radius:7px; }"
        )
        self.slider.sliderPressed.connect(self._on_press)
        self.slider.sliderReleased.connect(self._on_release)
        self.slider.sliderMoved.connect(self._on_moved)
        row.addWidget(self.slider, 1)

        self.time_lbl = QLabel("0:00 / 0:00")
        self.time_lbl.setStyleSheet("color:#5C3824;font-size:11px;font-weight:bold;")
        row.addWidget(self.time_lbl)

        self.tts.position_changed.connect(self._on_position)
        self.tts.duration_changed.connect(self._on_duration)
        self.tts.playing_changed.connect(self._on_playing)

    def _on_stop(self) -> None:
        self.tts.stop()
        self.hide()
        self.stopped.emit()

    def _on_press(self) -> None:
        self._is_seeking = True

    def _on_release(self) -> None:
        self._is_seeking = False
        self.tts.seek_ms(self.slider.value())

    def _on_moved(self, val: int) -> None:
        self.time_lbl.setText(f"{_fmt_ms(val)} / {_fmt_ms(self._duration_ms)}")

    def _on_position(self, pos: int) -> None:
        if not self._is_seeking:
            self.slider.setValue(pos)
            self.time_lbl.setText(f"{_fmt_ms(pos)} / {_fmt_ms(self._duration_ms)}")

    def _on_duration(self, dur: int) -> None:
        self._duration_ms = max(0, dur)
        self.slider.setRange(0, self._duration_ms)
        self.time_lbl.setText(f"{_fmt_ms(self.slider.value())} / {_fmt_ms(self._duration_ms)}")

    def _on_playing(self, playing: bool) -> None:
        self.play_btn.setText("⏸ Pause" if playing else "▶ Play")
