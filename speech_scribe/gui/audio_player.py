#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
🎵 Audio Player Widget - Speech Scribe Pro V3
Player de áudio integrado com sincronização de timestamps
"""

import math

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QSlider, QStyle, QWidget

from speech_scribe.core.i18n import get_i18n
from speech_scribe.core.timed_text import format_clock
from speech_scribe.utils.logger import logger


class AudioPlayerWidget(QWidget):
    """Widget de player de áudio com controles e sincronização"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.audio_output = QAudioOutput()
        self.player = QMediaPlayer()
        self.player.setAudioOutput(self.audio_output)
        self.duration = 0
        self.on_position_changed_callback = None
        self._pending_seek = None  # posição pedida antes de o arquivo abrir
        self._range = None  # trecho em reprodução: (início, fim) em ms
        self._range_entered = False

        self._init_ui()
        self._connect_signals()

    def _init_ui(self):
        """Inicializa interface do player"""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)

        # Botão Play/Pause
        self.play_btn = QPushButton()
        self.play_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay))
        self.play_btn.setFixedSize(32, 32)
        self.play_btn.setToolTip(get_i18n().t("player_play_tip"))

        # Botão Stop
        self.stop_btn = QPushButton()
        self.stop_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaStop))
        self.stop_btn.setFixedSize(32, 32)
        self.stop_btn.setToolTip("Parar")

        # Botões de skip
        self.back_btn = QPushButton()
        self.back_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaSkipBackward))
        self.back_btn.setFixedSize(32, 32)
        self.back_btn.setToolTip(get_i18n().t("player_back_tip"))

        self.forward_btn = QPushButton()
        self.forward_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaSkipForward))
        self.forward_btn.setFixedSize(32, 32)
        self.forward_btn.setToolTip(get_i18n().t("player_forward_tip"))

        # Slider de posição
        self.position_slider = QSlider(Qt.Orientation.Horizontal)
        self.position_slider.setRange(0, 0)
        self.position_slider.setToolTip("Posição do áudio")

        # Labels de tempo
        self.time_label = QLabel("00:00:00 / 00:00:00")
        self.time_label.setMinimumWidth(100)

        # Velocidade
        self.speed_combo = QComboBox()
        for speed in (0.5, 0.75, 1.0, 1.25, 1.5, 2.0):
            self.speed_combo.addItem(f"{speed:g}x", speed)
        self.speed_combo.setCurrentText("1x")
        self.speed_combo.setToolTip(get_i18n().t("playback_speed"))

        # Slider de volume
        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(70)
        self.volume_slider.setMaximumWidth(80)
        self.volume_slider.setToolTip("Volume")

        # Volume icon
        self.volume_label = QLabel("🔊")

        # Layout
        layout.addWidget(self.play_btn)
        layout.addWidget(self.stop_btn)
        layout.addWidget(self.back_btn)
        layout.addWidget(self.forward_btn)
        layout.addWidget(self.position_slider, 1)
        layout.addWidget(self.time_label)
        layout.addWidget(self.speed_combo)
        layout.addWidget(self.volume_label)
        layout.addWidget(self.volume_slider)

    def _connect_signals(self):
        """Conecta sinais do player"""
        self.play_btn.clicked.connect(self.toggle_play)
        self.stop_btn.clicked.connect(self.stop)
        self.back_btn.clicked.connect(lambda: self.skip(-5000))
        self.forward_btn.clicked.connect(lambda: self.skip(5000))

        self.position_slider.sliderMoved.connect(self.set_position)
        self.volume_slider.valueChanged.connect(self.set_volume)
        self.speed_combo.currentIndexChanged.connect(
            lambda: self.player.setPlaybackRate(self.speed_combo.currentData())
        )

        self.player.positionChanged.connect(self._on_position_changed)
        self.player.durationChanged.connect(self._on_duration_changed)
        self.player.playbackStateChanged.connect(self._on_state_changed)
        self.player.mediaStatusChanged.connect(self._on_media_status_changed)
        self.player.errorOccurred.connect(
            lambda _error, message: logger.warning(f"Player de áudio: {message}")
        )

        # Inicializar volume (PyQt6: escala 0.0–1.0)
        self.audio_output.setVolume(0.7)

    def load_file(self, file_path: str):
        """Carrega arquivo de áudio/vídeo"""
        try:
            self._pending_seek = None
            url = QUrl.fromLocalFile(file_path)
            self.player.setSource(url)
            logger.info(f"Áudio carregado: {file_path}")
        except Exception as e:
            logger.error(f"Erro ao carregar áudio: {e}")

    def play_range(self, start: float, end: float):
        """Toca só um trecho e pausa no fim dele"""
        self.seek_to_time(start)
        self._range = (int(start * 1000) - 500, math.ceil(end * 1000))
        self._range_entered = False
        self.player.play()

    def toggle_play(self):
        """Alterna entre play e pause"""
        self._range = None
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def stop(self):
        """Para reprodução"""
        self._range = None
        self.player.stop()

    def skip(self, ms: int):
        """Pula posição em milissegundos"""
        self._range = None
        new_pos = max(0, min(self.player.position() + ms, self.duration))
        self.player.setPosition(new_pos)

    def set_position(self, position: int):
        """Define posição do player"""
        self._range = None
        self.player.setPosition(position)

    def set_volume(self, volume: int):
        """Define volume"""
        # PyQt6: QAudioOutput usa escala 0.0–1.0
        self.audio_output.setVolume(volume / 100.0)
        if volume == 0:
            self.volume_label.setText("🔇")
        elif volume < 30:
            self.volume_label.setText("🔈")
        elif volume < 70:
            self.volume_label.setText("🔉")
        else:
            self.volume_label.setText("🔊")

    def seek_to_time(self, seconds: float):
        """Vai para um timestamp específico em segundos"""
        self._range = None
        # Arredonda para cima: um milissegundo a menos cairia na frase anterior
        position = math.ceil(seconds * 1000)
        if self.player.mediaStatus() == QMediaPlayer.MediaStatus.LoadingMedia:
            self._pending_seek = position
        else:
            self.player.setPosition(position)

    def _on_media_status_changed(self, status):
        """Aplica a posição pedida enquanto o arquivo ainda abria"""
        if self._pending_seek is not None and status in (
            QMediaPlayer.MediaStatus.LoadedMedia, QMediaPlayer.MediaStatus.BufferedMedia
        ):
            position, self._pending_seek = self._pending_seek, None
            self.player.setPosition(position)

    def _on_position_changed(self, position: int):
        """Callback quando posição muda"""
        if not self.position_slider.isSliderDown():
            self.position_slider.setValue(position)
        self._update_time_label()

        if self._range:
            begin, end = self._range
            # A posição de antes do salto ainda pode chegar aqui: só conta depois de entrar no trecho
            if begin <= position < end:
                self._range_entered = True
            elif self._range_entered:
                self._range = None
                self.player.pause()

        # Callback externo para sincronização
        if self.on_position_changed_callback:
            self.on_position_changed_callback(position / 1000.0)

    def _on_duration_changed(self, duration: int):
        """Callback quando duração é conhecida"""
        self.duration = duration
        self.position_slider.setRange(0, duration)
        self._update_time_label()

    def _on_state_changed(self, state):
        """Callback quando estado muda"""
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self.play_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPause))
        else:
            self.play_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay))

    def _update_time_label(self):
        """Atualiza label de tempo"""
        pos = self.player.position()
        dur = self.duration

        pos_str = format_clock(pos // 1000)
        dur_str = format_clock(dur // 1000)

        self.time_label.setText(f"{pos_str} / {dur_str}")
