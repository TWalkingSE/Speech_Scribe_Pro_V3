#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
🎤 Streaming/Microphone - Speech Scribe Pro V3
Transcrição em tempo real de áudio do microfone
"""

import shutil
import tempfile
import wave
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from speech_scribe.core.config import LANGUAGES, WHISPER_MODELS
from speech_scribe.core.i18n import get_i18n
from speech_scribe.core.transcription import TranscriptionOptions
from speech_scribe.gui.threads import ThreadKeeper, TranscriptionThread
from speech_scribe.gui.timed_transcript import TimedTranscriptWidget
from speech_scribe.utils.logger import logger

# Verificar disponibilidade de pyaudio
try:
    import pyaudio
    PYAUDIO_AVAILABLE = True
except ImportError:
    PYAUDIO_AVAILABLE = False
    logger.warning("PyAudio não disponível. Instale com: pip install pyaudio")


class AudioRecorder(QThread):
    """Thread para gravação de áudio"""
    level_changed = pyqtSignal(int)  # Nível de áudio 0-100
    recording_stopped = pyqtSignal(str)  # Caminho do arquivo gravado
    error = pyqtSignal(str)

    def __init__(self, device_index: int = None, sample_rate: int = 16000):
        super().__init__()
        self.device_index = device_index
        self.sample_rate = sample_rate
        self.channels = 1
        self.chunk_size = 1024
        self.format = pyaudio.paInt16 if PYAUDIO_AVAILABLE else None

        self._is_recording = True
        self.output_path = None

    def run(self):
        """Grava áudio do microfone direto no arquivo, para não perder nada em caso de falha"""
        if not PYAUDIO_AVAILABLE:
            self.error.emit("PyAudio não está disponível")
            return

        folder = Path(tempfile.mkdtemp(prefix='speech_scribe_rec_'))
        path = folder / f"gravacao_{datetime.now().strftime('%Y%m%d_%H%M%S')}.wav"
        p = pyaudio.PyAudio()
        stream = None
        recorded, failures, problem = 0, 0, "Nenhum áudio gravado"

        try:
            stream = p.open(
                format=self.format,
                channels=self.channels,
                rate=self.sample_rate,
                input=True,
                input_device_index=self.device_index,
                frames_per_buffer=self.chunk_size
            )
            logger.info("Gravação iniciada")

            with wave.open(str(path), 'wb') as wf:
                wf.setnchannels(self.channels)
                wf.setsampwidth(p.get_sample_size(self.format))
                wf.setframerate(self.sample_rate)

                while self._is_recording:
                    try:
                        data = stream.read(self.chunk_size, exception_on_overflow=False)
                    except OSError as e:
                        logger.warning(f"Erro ao ler áudio: {e}")
                        failures += 1
                        if failures >= 10:  # microfone desconectado
                            break
                        self.msleep(50)
                        continue
                    failures = 0
                    wf.writeframes(data)
                    recorded += len(data)
                    self.level_changed.emit(self._calculate_level(data))
        except Exception as e:
            logger.error(f"Erro na gravação: {e}")
            problem = str(e)
        finally:
            if stream is not None:
                stream.close()
            p.terminate()

        if recorded:
            self.output_path = str(path)
            logger.info(f"Gravação salva: {self.output_path}")
            self.recording_stopped.emit(self.output_path)
        else:
            shutil.rmtree(folder, ignore_errors=True)
            self.error.emit(problem)

    def stop_recording(self):
        """Para gravação"""
        self._is_recording = False

    def _calculate_level(self, data: bytes) -> int:
        """Calcula nível de áudio (0-100)"""
        import struct

        try:
            count = len(data) // 2
            shorts = struct.unpack(f"{count}h", data)

            # RMS
            sum_squares = sum(s * s for s in shorts)
            rms = (sum_squares / count) ** 0.5

            # Normalizar para 0-100
            level = min(100, int(rms / 327.67))
            return level

        except Exception:
            return 0


class StreamingWidget(QWidget):
    """Widget para transcrição de microfone em tempo real"""

    transcription_ready = pyqtSignal(dict)  # Resultado completo, com tempos

    def __init__(self, engine, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.recorder = None
        self.is_recording = False
        self.audio_path = None
        self._recordings = []  # já transcritas: apagadas ao fechar o programa
        self.threads = ThreadKeeper()

        self._init_ui()

    def _init_ui(self):
        """Inicializa interface"""
        layout = QVBoxLayout(self)

        # Status do PyAudio
        if not PYAUDIO_AVAILABLE:
            warning = QLabel("⚠️ PyAudio não disponível. Instale com: pip install pyaudio")
            warning.setStyleSheet("color: orange; padding: 10px;")
            layout.addWidget(warning)

        # Configurações
        config_group = QGroupBox("🎤 Configurações de Gravação")
        config_layout = QHBoxLayout(config_group)

        config_layout.addWidget(QLabel("Dispositivo:"))
        self.device_combo = QComboBox()
        self._populate_devices()
        config_layout.addWidget(self.device_combo)

        config_layout.addWidget(QLabel("Modelo:"))
        self.model_combo = QComboBox()
        self.model_combo.addItems(WHISPER_MODELS)
        self.model_combo.setCurrentText("base")  # Modelo rápido para tempo real
        config_layout.addWidget(self.model_combo)

        config_layout.addWidget(QLabel("Idioma:"))
        self.language_combo = QComboBox()
        self.language_combo.addItems(LANGUAGES)
        config_layout.addWidget(self.language_combo)

        config_layout.addStretch()
        layout.addWidget(config_group)

        # Nível de áudio
        level_layout = QHBoxLayout()
        level_layout.addWidget(QLabel("📊 Nível:"))
        self.level_bar = QProgressBar()
        self.level_bar.setRange(0, 100)
        self.level_bar.setTextVisible(False)
        self.level_bar.setStyleSheet("""
            QProgressBar {
                border: 1px solid #ccc;
                border-radius: 3px;
                height: 20px;
            }
            QProgressBar::chunk {
                background-color: #28a745;
            }
        """)
        level_layout.addWidget(self.level_bar, 1)
        layout.addLayout(level_layout)

        # Botões de controle
        control_layout = QHBoxLayout()

        self.record_btn = QPushButton("🔴 Iniciar Gravação")
        self.record_btn.setStyleSheet("""
            QPushButton {
                background-color: #dc3545;
                color: white;
                padding: 15px 30px;
                font-size: 14px;
                border-radius: 5px;
            }
            QPushButton:hover {
                background-color: #c82333;
            }
            QPushButton:disabled {
                background-color: #6c757d;
            }
        """)
        self.record_btn.setEnabled(PYAUDIO_AVAILABLE)

        self.stop_btn = QPushButton("⏹️ Parar e Transcrever")
        self.stop_btn.setEnabled(False)

        control_layout.addStretch()
        control_layout.addWidget(self.record_btn)
        control_layout.addWidget(self.stop_btn)
        control_layout.addStretch()

        layout.addLayout(control_layout)

        # Status
        self.status_label = QLabel("Pronto para gravar")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setStyleSheet("color: #666; font-style: italic;")
        layout.addWidget(self.status_label)

        # Texto transcrito
        result_group = QGroupBox("📝 Transcrição")
        result_layout = QVBoxLayout(result_group)

        self.transcript = TimedTranscriptWidget()
        self.transcript.follow_check.hide()  # não há player nesta aba
        result_layout.addWidget(self.transcript)

        # Botões de ação
        action_layout = QHBoxLayout()
        self.copy_btn = QPushButton("📋 Copiar")
        self.use_btn = QPushButton("✅ Usar Transcrição")
        self.save_audio_btn = QPushButton(get_i18n().t("save_recording"))
        self.save_audio_btn.setToolTip(get_i18n().t("save_recording_tip"))
        self.save_audio_btn.setEnabled(False)
        self.clear_btn = QPushButton("🗑️ Limpar")

        action_layout.addWidget(self.copy_btn)
        action_layout.addWidget(self.use_btn)
        action_layout.addWidget(self.save_audio_btn)
        action_layout.addWidget(self.clear_btn)
        action_layout.addStretch()

        result_layout.addLayout(action_layout)
        layout.addWidget(result_group)

        # Conectar sinais
        self._connect_signals()

    def _populate_devices(self):
        """Popula combo de dispositivos de áudio"""
        self.device_combo.clear()
        self.device_combo.addItem("Padrão do Sistema", None)

        if not PYAUDIO_AVAILABLE:
            return

        try:
            p = pyaudio.PyAudio()

            for i in range(p.get_device_count()):
                info = p.get_device_info_by_index(i)
                if info['maxInputChannels'] > 0:
                    name = info['name']
                    self.device_combo.addItem(name, i)

            p.terminate()

        except Exception as e:
            logger.error(f"Erro ao listar dispositivos: {e}")

    def _connect_signals(self):
        """Conecta sinais"""
        self.record_btn.clicked.connect(self._toggle_recording)
        self.stop_btn.clicked.connect(self._stop_recording)
        self.copy_btn.clicked.connect(self._copy_text)
        self.use_btn.clicked.connect(self._use_transcription)
        self.save_audio_btn.clicked.connect(self._save_audio)
        self.clear_btn.clicked.connect(self._clear_text)

    def _toggle_recording(self):
        """Inicia/para gravação"""
        if self.is_recording:
            self._stop_recording()
        else:
            self._start_recording()

    def _start_recording(self):
        """Inicia gravação"""
        device_index = self.device_combo.currentData()

        self.recorder = AudioRecorder(device_index=device_index)
        self.recorder.level_changed.connect(self._on_level_changed)
        self.recorder.recording_stopped.connect(self._on_recording_stopped)
        self.recorder.error.connect(self._on_error)

        self.threads.start(self.recorder)

        self.is_recording = True
        self.record_btn.setText("🔴 Gravando...")
        self.stop_btn.setEnabled(True)
        self.status_label.setText("Gravando... Fale no microfone")

    def _stop_recording(self):
        """Para gravação e inicia transcrição"""
        if self.recorder:
            self.recorder.stop_recording()

        self.is_recording = False
        self.record_btn.setText("🔴 Iniciar Gravação")
        self.stop_btn.setEnabled(False)
        self.status_label.setText("Processando transcrição...")

    def _on_level_changed(self, level: int):
        """Atualiza barra de nível"""
        self.level_bar.setValue(level)

    def _on_recording_stopped(self, audio_path: str):
        """Callback quando gravação para - inicia transcrição em thread separada"""
        self.status_label.setText("Transcrevendo áudio...")
        self.level_bar.setValue(0)

        self.audio_path = audio_path
        self.is_recording = False
        self.record_btn.setText("🔴 Iniciar Gravação")
        self.record_btn.setEnabled(False)
        self.stop_btn.setEnabled(False)
        self.save_audio_btn.setEnabled(True)
        self.transcript.begin_live()

        thread = TranscriptionThread(
            audio_path,
            TranscriptionOptions(
                model=self.model_combo.currentText(),
                language=self.language_combo.currentText(),
            ),
            self.engine,
        )
        thread.status.connect(self.status_label.setText)
        thread.segment_ready.connect(self.transcript.append_live)
        thread.completed.connect(self._on_transcription_done)
        thread.error.connect(self._on_transcription_failed)
        self.threads.start(thread)

    def _on_transcription_done(self, result: dict):
        """Callback quando transcrição do microfone termina com sucesso"""
        self._recordings.append(self.audio_path)
        self.record_btn.setEnabled(PYAUDIO_AVAILABLE)
        self.transcript.set_result(result)
        self.status_label.setText(
            "Transcrição concluída!" if result.get('text') else "Nenhuma fala detectada no áudio"
        )
        logger.info("Transcrição de microfone concluída")

    def _on_transcription_failed(self, error: str):
        """A gravação não pode ser refeita: em caso de falha, o arquivo é mantido"""
        self.record_btn.setEnabled(PYAUDIO_AVAILABLE)
        self.transcript.clear()
        self._on_error(f"{error}\n{get_i18n().t('recording_kept')} {self.audio_path}")

    def _on_error(self, error: str):
        """Callback de erro"""
        self.status_label.setText(f"Erro: {error}")
        self.is_recording = False
        self.record_btn.setText("🔴 Iniciar Gravação")
        self.stop_btn.setEnabled(False)
        self.level_bar.setValue(0)
        logger.error(f"Erro no streaming: {error}")

    def _copy_text(self):
        """Copia texto para clipboard"""
        from PyQt6.QtWidgets import QApplication
        text = self.transcript.text()
        if text:
            QApplication.clipboard().setText(text)
            self.status_label.setText("Texto copiado!")

    def _clear_text(self):
        """Limpa texto da transcrição"""
        self.transcript.clear()
        self.status_label.setText("Pronto para gravar")

    def _use_transcription(self):
        """Envia o resultado, com tempos, para a aba principal"""
        result = self.transcript.result
        if result and result.get('text'):
            self.transcription_ready.emit(result)
            self.status_label.setText("Transcrição enviada para aba principal")

    def _save_audio(self):
        """Guarda a gravação em um lugar escolhido pelo usuário"""
        target, _ = QFileDialog.getSaveFileName(
            self, get_i18n().t("save_recording"), Path(self.audio_path).name, "WAV (*.wav)"
        )
        if not target:
            return
        try:
            shutil.copyfile(self.audio_path, target)
        except OSError as e:
            self._on_error(str(e))
            return
        if self.transcript.result:
            self.transcript.result.setdefault('source', {})['file'] = target
        self.status_label.setText(f"Áudio salvo: {Path(target).name}")

    def cleanup(self):
        """Encerra a gravação e apaga os temporários já transcritos. Chamado ao fechar."""
        if self.recorder:
            self.recorder.stop_recording()
        self.threads.stop_all()
        for path in self._recordings:
            try:
                Path(path).unlink(missing_ok=True)
                Path(path).parent.rmdir()  # pasta criada só para a gravação; falha se não estiver vazia
            except OSError as e:
                logger.warning(f"Gravação temporária não removida: {e}")
        self._recordings.clear()
