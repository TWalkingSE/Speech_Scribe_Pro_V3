#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
🎙️ Speech Scribe Pro V3 - Main Window
Janela principal da aplicação de transcrição
Arquitetura modular - importa dos módulos do pacote speech_scribe
"""

import copy
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

try:
    from PyQt6.QtCore import Qt, QThread, QTimer, QUrl, pyqtSignal
    from PyQt6.QtGui import QKeySequence, QShortcut, QTextCursor
    from PyQt6.QtWidgets import (
        QApplication,
        QCheckBox,
        QComboBox,
        QDialog,
        QFileDialog,
        QFrame,
        QGridLayout,
        QGroupBox,
        QHBoxLayout,
        QHeaderView,
        QInputDialog,
        QLabel,
        QLineEdit,
        QListWidget,
        QMainWindow,
        QMessageBox,
        QProgressDialog,
        QPushButton,
        QScrollArea,
        QSlider,
        QSpinBox,
        QTableWidget,
        QTableWidgetItem,
        QTabWidget,
        QTextEdit,
        QVBoxLayout,
        QWidget,
    )
    PyQt6_available = True
except ImportError:
    import traceback
    with open("pyqt6_import_error.txt", "w") as f: f.write(traceback.format_exc())
    PyQt6_available = False

from speech_scribe.core.analysis import SmartAnalyzer
from speech_scribe.core.audio_io import probe_audio
from speech_scribe.core.config import LANGUAGES, WHISPER_MODELS, AppConfig
from speech_scribe.core.dependencies import SmartDependencyManager
from speech_scribe.core.diarization import SpeakerDiarization
from speech_scribe.core.exceptions import TranscriptionCancelled
from speech_scribe.core.hardware import ModernHardwareDetector
from speech_scribe.core.i18n import get_i18n
from speech_scribe.core.settings import get_user_settings
from speech_scribe.core.timed_text import MODE_PARAGRAPH, render
from speech_scribe.core.transcription import IntelligentTranscriptionEngine, TranscriptionOptions
from speech_scribe.core.version_checker import check_for_updates, get_update_message
from speech_scribe.utils.logger import logger

# Importar módulos de melhorias
try:
    from speech_scribe.core.history import get_history
    from speech_scribe.core.presets import get_preset_manager
    ENHANCEMENTS_AVAILABLE = True
except ImportError:
    ENHANCEMENTS_AVAILABLE = False
    logger.info("Módulos de melhorias não disponíveis")

# Importar exportadores
try:
    from speech_scribe.core.exporters import get_export_manager
    EXPORTERS_AVAILABLE = True
except (ImportError, Exception):
    EXPORTERS_AVAILABLE = False
    logger.info("Módulos de exportação avançada não disponíveis")

# Importar novos módulos de melhorias
try:
    from speech_scribe.core.translator import SUPPORTED_LANGUAGES, TranscriptionTranslator
    TRANSLATOR_AVAILABLE = True
except ImportError:
    TRANSLATOR_AVAILABLE = False
    SUPPORTED_LANGUAGES = {}

try:
    from speech_scribe.gui.themes import get_theme_manager
    THEMES_AVAILABLE = True
except ImportError:
    THEMES_AVAILABLE = False

# Importar embutidor de legendas
try:
    from speech_scribe.core.subtitle_embedder import check_ffmpeg, embed_subtitle_from_transcription, is_video_file
    SUBTITLE_EMBEDDER_AVAILABLE = True
except ImportError:
    SUBTITLE_EMBEDDER_AVAILABLE = False

if PyQt6_available:
    from speech_scribe.gui.export_dialog import ExportDialog
    from speech_scribe.gui.threads import AnalysisThread, FunctionWorker, ThreadKeeper, TranscriptionThread
    from speech_scribe.gui.timed_transcript import TimedTranscriptWidget
    from speech_scribe.gui.widgets import ModernUIBuilder

    # Importar módulos opcionais de GUI
    try:
        from speech_scribe.gui.audio_player import AudioPlayerWidget
        AUDIO_PLAYER_AVAILABLE = True
    except ImportError:
        AUDIO_PLAYER_AVAILABLE = False

    try:
        from speech_scribe.gui.waveform import WaveformWidget
        WAVEFORM_AVAILABLE = True
    except ImportError:
        WAVEFORM_AVAILABLE = False

    try:
        from speech_scribe.gui.batch_processor import BatchProcessorWidget
        BATCH_AVAILABLE = True
    except ImportError:
        BATCH_AVAILABLE = False

    try:
        from speech_scribe.gui.streaming import PYAUDIO_AVAILABLE, StreamingWidget
        STREAMING_AVAILABLE = True
    except ImportError:
        STREAMING_AVAILABLE = False
        PYAUDIO_AVAILABLE = False

    class SpeechScribeProV3(QMainWindow):
        """Aplicação principal modernizada"""

        def __init__(self):
            super().__init__()
            self.config = AppConfig()
            self.hardware = ModernHardwareDetector()
            self.engine = IntelligentTranscriptionEngine(self.config, self.hardware)
            self.analyzer = SmartAnalyzer()
            self.ui_builder = ModernUIBuilder(self.config)
            self.diarization = SpeakerDiarization()

            self.current_file = None
            self.transcription_result = None
            self.threads = ThreadKeeper()
            self.transcription_thread = None  # transcrição em andamento
            self._subtitle_worker = None
            self._chat_worker = None
            self._player_file = None  # arquivo aberto no player
            self._current_preset = None

            # Correções vão para o histórico pouco depois da última edição
            self._history_id = None
            self._save_timer = QTimer(self)
            self._save_timer.setSingleShot(True)
            self._save_timer.setInterval(2000)
            self._save_timer.timeout.connect(self._save_edits)

            # Melhorias: Histórico e Presets
            if ENHANCEMENTS_AVAILABLE:
                self.history = get_history()
                self.preset_manager = get_preset_manager()
            else:
                self.history = None
                self.preset_manager = None

            # Busca no texto
            self.search_matches = []
            self.current_search_index = -1

            # Novos módulos: Tradutor e Temas
            self.translator = TranscriptionTranslator() if TRANSLATOR_AVAILABLE else None
            self.theme_manager = get_theme_manager() if THEMES_AVAILABLE else None
            self.current_theme = 'light'

            # Configurações persistentes do usuário
            self.user_settings = get_user_settings()

            # Internacionalização
            self.i18n = get_i18n(self.user_settings.get_interface_language())

            self.init_ui()
            self._connect_events()
            self._setup_shortcuts()
            self._restore_user_settings()

            # Verificar status do Ollama na inicialização
            QTimer.singleShot(1000, self._check_ollama_status)

            # Verificar atualizações (3s delay para não atrasar inicialização)
            QTimer.singleShot(3000, self._check_for_updates)

            logger.info(f"Speech Scribe Pro V3 iniciado | {self.hardware.get_device_info()}")

        # ================================
        # UI INITIALIZATION
        # ================================

        def init_ui(self):
            """Inicializa interface moderna"""
            self.setWindowTitle(f"{self.config.app_name} | Hardware: {self.hardware.get_device_info()}")
            self.setGeometry(100, 100, 1200, 800)
            self.setMinimumSize(800, 600)

            # Aplicar tema moderno
            self.setStyleSheet(self.ui_builder.theme)

            # Widget central
            central_widget = QWidget()
            self.setCentralWidget(central_widget)

            # Layout principal
            main_layout = QVBoxLayout(central_widget)

            # Cabeçalho
            header = self._create_header()
            main_layout.addWidget(header)

            # Área principal com tabs
            tab_widget = self.tabs = QTabWidget()

            # Tab 1: Transcrição
            transcription_tab = self._create_transcription_tab()
            tab_widget.addTab(self._scrollable(transcription_tab), self.i18n.t("tab_transcription"))

            # Tab 2: Análise
            analysis_tab = self._create_analysis_tab()
            tab_widget.addTab(self._scrollable(analysis_tab), self.i18n.t("tab_analysis"))

            # Tab 3: Configurações
            settings_tab = self._create_settings_tab()
            tab_widget.addTab(self._scrollable(settings_tab), self.i18n.t("tab_settings"))

            # Tab 4: Processamento em Lote
            if BATCH_AVAILABLE:
                batch_tab = self._create_batch_tab()
                tab_widget.addTab(batch_tab, self.i18n.t("tab_batch"))

            # Tab 5: Microfone/Streaming
            if STREAMING_AVAILABLE:
                streaming_tab = self._create_streaming_tab()
                tab_widget.addTab(streaming_tab, self.i18n.t("tab_microphone"))

            main_layout.addWidget(tab_widget)

            # Status bar moderna
            self._create_status_bar()

        @staticmethod
        def _scrollable(content: QWidget) -> QScrollArea:
            """Em janelas pequenas o conteúdo rola, em vez de ser esmagado"""
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setFrameShape(QFrame.Shape.NoFrame)
            area.setWidget(content)
            return area

        def _create_header(self) -> QWidget:
            """Cria cabeçalho moderno"""
            header = QWidget()
            header.setMaximumHeight(60)
            layout = QHBoxLayout(header)

            # Logo/Título
            title_label = QLabel(f"🎙️ {self.config.app_name}")
            title_label.setStyleSheet("""
                font-size: 24px;
                font-weight: bold;
                color: #0078d4;
                padding: 10px;
            """)

            # Informações do sistema
            sys_info = QLabel(self.hardware.get_device_info())
            sys_info.setStyleSheet("""
                color: #888888;
                font-size: 12px;
                padding: 10px;
            """)

            layout.addWidget(title_label)
            layout.addStretch()
            layout.addWidget(sys_info)

            # Botão de tema (Dark/Light)
            if THEMES_AVAILABLE:
                self.theme_btn = QPushButton("🌙 Tema Escuro")
                self.theme_btn.setToolTip("Alternar entre tema claro e escuro")
                layout.addWidget(self.theme_btn)

            return header

        def _create_transcription_tab(self) -> QWidget:
            """Cria aba de transcrição"""
            tab = QWidget()
            layout = QVBoxLayout(tab)

            # Seletor de arquivo - guardar referências diretamente
            file_selector = self.ui_builder.create_file_selector(self)
            layout.addWidget(file_selector)
            self.file_edit = file_selector.file_edit
            self.select_btn = file_selector.select_btn
            self.drop_label = file_selector.drop_label

            # Configurações de transcrição
            self.config_group = config_group = QGroupBox("Configurações de Transcrição")
            config_layout = QVBoxLayout(config_group)
            row = QHBoxLayout()

            # Preset de qualidade
            row.addWidget(QLabel("Preset:"))
            self.preset_combo = QComboBox()
            if self.preset_manager:
                self.preset_combo.addItems(self.preset_manager.get_preset_names())
                self.preset_combo.setCurrentText("⚖️ Balanceado")
            else:
                self.preset_combo.addItems(["Balanceado", "Rápido", "Máxima Qualidade"])
            self.preset_combo.setToolTip("Perfis pré-configurados para diferentes cenários")
            if self.preset_manager:
                for i in range(self.preset_combo.count()):
                    preset = self.preset_manager.get_by_name(self.preset_combo.itemText(i))
                    self.preset_combo.setItemData(i, preset.description, Qt.ItemDataRole.ToolTipRole)
            row.addWidget(self.preset_combo, 1)

            # Modelo: começa pelo recomendado para o hardware
            row.addWidget(QLabel("Modelo:"))
            self.model_combo = QComboBox()
            self.model_combo.addItems(WHISPER_MODELS)
            recommended_model = self.hardware.optimizations.get('recommended_model', 'small')
            model_index = self.model_combo.findText(recommended_model)
            if model_index >= 0:
                self.model_combo.setCurrentIndex(model_index)
            self.model_combo.setToolTip(f"Modelo recomendado para seu hardware: {recommended_model}")
            row.addWidget(self.model_combo, 1)

            # Idioma
            row.addWidget(QLabel("Idioma:"))
            self.lang_combo = QComboBox()
            self.lang_combo.addItems(LANGUAGES)
            row.addWidget(self.lang_combo, 1)
            config_layout.addLayout(row)

            # Diarização (separação de vozes)
            row = QHBoxLayout()
            self.diarization_check = QCheckBox("🎭 Reconhecimento de Oradores")
            self.diarization_check.setEnabled(self.diarization.available)
            row.addWidget(self.diarization_check)

            # Informar quantas pessoas falam melhora a separação de vozes
            self.speakers_spin = QSpinBox()
            self.speakers_spin.setRange(0, 20)
            self.speakers_spin.setSpecialValueText(self.i18n.t("num_speakers_auto"))
            self.speakers_spin.setToolTip(self.i18n.t("num_speakers"))
            self.speakers_spin.setEnabled(False)
            self.diarization_check.toggled.connect(self.speakers_spin.setEnabled)
            if self.diarization.available:
                self.diarization_check.setToolTip("Identifica diferentes oradores no áudio")
                row.addWidget(QLabel(self.i18n.t("num_speakers")))
                row.addWidget(self.speakers_spin)
            else:
                self.diarization_check.setToolTip(self.diarization.unavailable_reason)
                row.addWidget(QLabel("❌ Indisponível (verifique .env)"))
            row.addSpacing(24)

            # Embutir legenda em vídeo
            self.embed_subtitle_check = QCheckBox("🎬 Embutir Legenda no Vídeo")
            self.embed_subtitle_check.setToolTip(
                "Após transcrever um vídeo, criar uma cópia dele com a legenda.\n"
                "Requer FFmpeg instalado no sistema."
            )
            ffmpeg_ok = SUBTITLE_EMBEDDER_AVAILABLE and check_ffmpeg()
            self.embed_subtitle_check.setEnabled(ffmpeg_ok)
            row.addWidget(self.embed_subtitle_check)

            self.subtitle_mode_combo = QComboBox()
            self.subtitle_mode_combo.addItem(self.i18n.t("subtitle_burned"), True)
            self.subtitle_mode_combo.addItem(self.i18n.t("subtitle_track"), False)
            row.addWidget(self.subtitle_mode_combo if ffmpeg_ok else QLabel("❌ FFmpeg não encontrado"))
            row.addStretch()
            config_layout.addLayout(row)

            # Vocabulário: nomes próprios e siglas que o modelo costuma errar
            row = QHBoxLayout()
            row.addWidget(QLabel(self.i18n.t("vocabulary")))
            self.hotwords_edit = QLineEdit()
            self.hotwords_edit.setPlaceholderText(self.i18n.t("vocabulary_hint"))
            row.addWidget(self.hotwords_edit)
            config_layout.addLayout(row)

            layout.addWidget(config_group)

            # Botão de transcrição e histórico
            btn_layout = QHBoxLayout()
            self.transcribe_btn = QPushButton(self.i18n.t("start_transcription"))
            self.transcribe_btn.setMinimumHeight(40)
            btn_layout.addWidget(self.transcribe_btn)

            self.cancel_btn = QPushButton(self.i18n.t("cancel"))
            self.cancel_btn.setMinimumHeight(40)
            self.cancel_btn.setEnabled(False)
            self.cancel_btn.setStyleSheet("QPushButton { background-color: #c0392b; } QPushButton:hover { background-color: #e74c3c; }")
            btn_layout.addWidget(self.cancel_btn)

            self.history_btn = QPushButton(self.i18n.t("history"))
            self.history_btn.setMinimumHeight(40)
            self.history_btn.setToolTip("Ver transcrições anteriores (Ctrl+H)")
            btn_layout.addWidget(self.history_btn)

            self.queue_btn = QPushButton("📋 Fila")
            self.queue_btn.setMinimumHeight(40)
            self.queue_btn.setToolTip("Adicionar arquivos à fila de transcrição")
            self.queue_btn.clicked.connect(self._toggle_queue)
            btn_layout.addWidget(self.queue_btn)

            # Recolhe as opções para dar espaço à transcrição
            self.options_btn = QPushButton(self.i18n.t("options"))
            self.options_btn.setMinimumHeight(40)
            self.options_btn.setCheckable(True)
            self.options_btn.setChecked(True)
            self.options_btn.setToolTip(self.i18n.t("options_tip"))
            self.options_btn.toggled.connect(config_group.setVisible)
            btn_layout.addWidget(self.options_btn)

            layout.addLayout(btn_layout)

            # Fila de transcrição (oculta por padrão)
            self.queue_widget = QWidget()
            queue_layout = QVBoxLayout(self.queue_widget)
            queue_layout.setContentsMargins(0, 0, 0, 0)

            queue_header = QHBoxLayout()
            queue_header.addWidget(QLabel("📋 Fila de Transcrição:"))
            self.queue_add_btn = QPushButton("➕ Adicionar")
            self.queue_add_btn.clicked.connect(self._queue_add_files)
            queue_header.addWidget(self.queue_add_btn)
            self.queue_clear_btn = QPushButton("🧹 Limpar")
            self.queue_clear_btn.clicked.connect(self._queue_clear)
            queue_header.addWidget(self.queue_clear_btn)
            self.queue_start_btn = QPushButton("▶️ Processar Fila")
            self.queue_start_btn.clicked.connect(self._queue_start)
            queue_header.addWidget(self.queue_start_btn)
            queue_header.addStretch()
            queue_layout.addLayout(queue_header)

            self.queue_list = QListWidget()
            self.queue_list.setMaximumHeight(120)
            self.queue_list.setToolTip(self.i18n.t("batch_open_tip"))
            self.queue_list.itemDoubleClicked.connect(self._queue_open_item)
            queue_layout.addWidget(self.queue_list)

            self.queue_widget.hide()
            layout.addWidget(self.queue_widget)

            # Estado da fila: itens {'path', 'icon', 'error', 'record_id'}
            self._queue_items = []
            self._queue_current = None

            # Painel de progresso
            progress_panel = self.ui_builder.create_progress_panel(self)
            layout.addWidget(progress_panel)
            self.progress_bar = progress_panel.progress_bar
            self.status_label = progress_panel.status_label

            # Resultado da transcrição
            result_group = QGroupBox("Resultado da Transcrição")
            result_layout = QVBoxLayout(result_group)

            # Widget de busca (inicialmente oculto)
            self.search_widget = QWidget()
            search_layout = QHBoxLayout(self.search_widget)
            search_layout.setContentsMargins(5, 5, 5, 5)

            self.search_input = QLineEdit()
            self.search_input.setPlaceholderText("Buscar no texto... (Ctrl+F)")
            search_layout.addWidget(self.search_input)

            self.search_results_label = QLabel("0/0")
            self.search_results_label.setMinimumWidth(50)
            search_layout.addWidget(self.search_results_label)

            search_prev_btn = QPushButton("◀")
            search_prev_btn.setMaximumWidth(30)
            search_prev_btn.clicked.connect(self._search_prev)
            search_layout.addWidget(search_prev_btn)

            search_next_btn = QPushButton("▶")
            search_next_btn.setMaximumWidth(30)
            search_next_btn.clicked.connect(self._search_next)
            search_layout.addWidget(search_next_btn)

            search_close_btn = QPushButton("✕")
            search_close_btn.setMaximumWidth(30)
            search_close_btn.clicked.connect(self._close_search)
            search_layout.addWidget(search_close_btn)

            self.search_widget.hide()
            result_layout.addWidget(self.search_widget)

            self.transcript = TimedTranscriptWidget()
            self.transcript.edited.connect(self._save_timer.start)
            self.transcript.seek_requested.connect(self._seek_in_result)
            self.transcript.mode_changed.connect(
                lambda _mode: self._on_search_text_changed(self.search_input.text())
            )
            result_layout.addWidget(self.transcript, 1)

            # Botões de ação
            action_layout = QHBoxLayout()

            self.copy_btn = QPushButton(self.i18n.t("copy"))
            self.save_btn = QPushButton(self.i18n.t("save"))
            self.export_btn = QPushButton(self.i18n.t("export"))
            self.search_btn = QPushButton(self.i18n.t("search"))
            self.search_btn.setToolTip("Buscar no texto (Ctrl+F)")
            self.clear_btn = QPushButton(self.i18n.t("clear"))
            self.clear_btn.setToolTip("Limpar transcrição atual")

            action_layout.addWidget(self.copy_btn)
            action_layout.addWidget(self.save_btn)
            action_layout.addWidget(self.export_btn)
            action_layout.addWidget(self.search_btn)
            action_layout.addWidget(self.clear_btn)

            # Botão de tradução
            if TRANSLATOR_AVAILABLE:
                self.translate_btn = QPushButton(self.i18n.t("translate"))
                self.translate_btn.setToolTip("Traduzir transcrição para outro idioma")
                action_layout.addWidget(self.translate_btn)

            self.subtitle_btn = QPushButton(self.i18n.t("subtitle_video"))
            self.subtitle_btn.setToolTip(self.i18n.t("subtitle_video_tip"))
            self.subtitle_btn.setEnabled(ffmpeg_ok)
            action_layout.addWidget(self.subtitle_btn)

            action_layout.addStretch()

            result_layout.addLayout(action_layout)

            # Player de áudio
            if AUDIO_PLAYER_AVAILABLE:
                self.audio_player = AudioPlayerWidget()
                result_layout.addWidget(self.audio_player)
            else:
                self.audio_player = None

            # Waveform
            if WAVEFORM_AVAILABLE:
                self.waveform = WaveformWidget()
                self.waveform.position_clicked.connect(self._on_waveform_clicked)
                result_layout.addWidget(self.waveform)
            else:
                self.waveform = None

            layout.addWidget(result_group, 1)

            return tab

        def _create_analysis_tab(self) -> QWidget:
            """Cria aba de análise"""
            tab = QWidget()
            layout = QVBoxLayout(tab)

            # Opções de análise básica (sem IA)
            options_group = QGroupBox("📊 Análise Básica (Local)")
            options_layout = QGridLayout(options_group)

            self.keywords_check = QCheckBox("Palavras-chave")
            self.summary_check = QCheckBox("Resumo Automático")
            self.entities_check = QCheckBox("Extração de Entidades")
            self.topics_check = QCheckBox("Identificação de Tópicos")
            self.sentiment_check = QCheckBox("Análise de Sentimento")

            options_layout.addWidget(self.keywords_check, 0, 0)
            options_layout.addWidget(self.summary_check, 0, 1)
            options_layout.addWidget(self.entities_check, 1, 0)
            options_layout.addWidget(self.topics_check, 1, 1)
            options_layout.addWidget(self.sentiment_check, 2, 0)

            # Opções Ollama
            ollama_group = QGroupBox("🤖 Análise com Ollama (IA Local)")
            ollama_layout = QVBoxLayout(ollama_group)

            self.use_ollama_check = QCheckBox("Usar análise Ollama")
            ollama_layout.addWidget(self.use_ollama_check)

            # Tipos de análise Ollama
            ollama_types_layout = QGridLayout()
            self.ollama_general_check = QCheckBox("Análise Geral")
            self.ollama_summary_check = QCheckBox("Resumo Inteligente")
            self.ollama_sentiment_check = QCheckBox("Análise de Sentimento")
            self.ollama_keywords_check = QCheckBox("Extração de Palavras-chave")
            self.ollama_correction_check = QCheckBox("Correção de Texto")
            self.ollama_reasoning_check = QCheckBox("Raciocínio Profundo")

            ollama_types_layout.addWidget(self.ollama_general_check, 0, 0)
            ollama_types_layout.addWidget(self.ollama_summary_check, 0, 1)
            ollama_types_layout.addWidget(self.ollama_sentiment_check, 1, 0)
            ollama_types_layout.addWidget(self.ollama_keywords_check, 1, 1)
            ollama_types_layout.addWidget(self.ollama_correction_check, 2, 0)
            ollama_types_layout.addWidget(self.ollama_reasoning_check, 2, 1)

            self.ollama_minutes_check = QCheckBox(self.i18n.t("minutes_check"))
            ollama_types_layout.addWidget(self.ollama_minutes_check, 3, 0)

            self.ollama_investigation_check = QCheckBox(self.i18n.t("investigation_check"))
            self.ollama_investigation_check.setToolTip(self.i18n.t("investigation_tip"))
            self.ollama_investigation_check.toggled.connect(
                lambda checked: checked and self.use_ollama_check.setChecked(True)
            )
            ollama_types_layout.addWidget(self.ollama_investigation_check, 3, 1)

            ollama_layout.addLayout(ollama_types_layout)

            # Seleção de modelo Ollama
            model_layout = QHBoxLayout()
            model_layout.addWidget(QLabel("Modelo:"))
            self.ollama_model_combo = QComboBox()
            # Modelo Auto + modelos serão carregados dinamicamente
            self.ollama_model_combo.addItem("Auto (Melhor Disponível)")
            self.ollama_model_combo.setToolTip(
                "Selecione um modelo Ollama para análise.\n"
                "Clique em 🔄 para atualizar a lista de modelos disponíveis."
            )
            model_layout.addWidget(self.ollama_model_combo)

            self.refresh_ollama_btn = QPushButton("🔄")
            self.refresh_ollama_btn.setMaximumWidth(30)
            self.refresh_ollama_btn.setToolTip("Atualizar lista de modelos")
            model_layout.addWidget(self.refresh_ollama_btn)

            ollama_layout.addLayout(model_layout)

            # Status do Ollama
            self.ollama_status = QLabel("Status: Verificando...")
            self.ollama_status.setStyleSheet("color: #888888; font-size: 11px;")
            ollama_layout.addWidget(self.ollama_status)

            options_layout.addWidget(ollama_group, 3, 0, 1, 2)

            # Botões de análise
            buttons_layout = QHBoxLayout()

            self.analyze_btn = QPushButton("🧠 Analisar Transcrição")
            self.analyze_btn.setMinimumHeight(40)
            buttons_layout.addWidget(self.analyze_btn)

            self.chat_btn = QPushButton("💬 Chat com IA")
            self.chat_btn.setMinimumHeight(40)
            buttons_layout.addWidget(self.chat_btn)

            options_layout.addLayout(buttons_layout, 4, 0, 1, 2)

            layout.addWidget(options_group)

            # Área de chat (inicialmente oculta)
            self.chat_widget = QWidget()
            chat_layout = QVBoxLayout(self.chat_widget)

            chat_input_layout = QHBoxLayout()
            self.chat_input = QLineEdit()
            self.chat_input.setPlaceholderText("Faça uma pergunta sobre a transcrição...")
            chat_input_layout.addWidget(self.chat_input)

            self.send_btn = QPushButton("Enviar")
            chat_input_layout.addWidget(self.send_btn)

            chat_layout.addLayout(chat_input_layout)

            self.chat_history = QTextEdit()
            self.chat_history.setMaximumHeight(200)
            self.chat_history.setPlaceholderText("Histórico do chat aparecerá aqui...")
            chat_layout.addWidget(self.chat_history)

            self.chat_widget.setVisible(False)
            layout.addWidget(self.chat_widget)

            # Resultados da análise
            self.analysis_results = QTextEdit()
            self.analysis_results.setPlaceholderText("Os resultados da análise aparecerão aqui...")
            layout.addWidget(self.analysis_results)

            return tab

        def _create_settings_tab(self) -> QWidget:
            """Cria aba de configurações"""
            tab = QWidget()
            layout = QVBoxLayout(tab)

            # Configurações de hardware
            hw_group = QGroupBox("Configurações de Hardware")
            hw_layout = QGridLayout(hw_group)

            hw_layout.addWidget(QLabel("Dispositivo:"), 0, 0)
            self._auto_device = self.hardware.optimizations['device']
            self.device_combo = QComboBox()
            self.device_combo.addItems(["auto", "cpu"])
            if self.hardware.info['cuda_functional']:
                self.device_combo.addItem("cuda")
            self.device_combo.currentTextChanged.connect(self._on_device_changed)
            hw_layout.addWidget(self.device_combo, 0, 1)

            hw_layout.addWidget(QLabel("Workers:"), 1, 0)
            self.workers_spin = QSpinBox()
            self.workers_spin.setRange(1, 16)
            self.workers_spin.setValue(self.hardware.optimizations['num_workers'])
            self.workers_spin.valueChanged.connect(self._on_workers_changed)
            hw_layout.addWidget(self.workers_spin, 1, 1)

            # Configurações específicas de GPU
            if self.hardware.info['cuda_functional']:
                # Seleção de GPU (multi-device)
                gpu_list = self.hardware.info.get('gpu_info', [])
                if len(gpu_list) > 1:
                    hw_layout.addWidget(QLabel("GPU:"), 2, 0)
                    self.gpu_device_combo = QComboBox()
                    self.gpu_device_combo.addItem("Auto (Melhor GPU)", -1)
                    for gpu in gpu_list:
                        self.gpu_device_combo.addItem(
                            f"GPU {gpu['id']}: {gpu['name']} ({gpu['vram_total_gb']:.1f}GB)", gpu['id']
                        )
                    self.gpu_device_combo.currentIndexChanged.connect(self._on_gpu_device_changed)
                    hw_layout.addWidget(self.gpu_device_combo, 2, 1)
                    vram_row = 3
                else:
                    vram_row = 2

                hw_layout.addWidget(QLabel("Uso VRAM:"), vram_row, 0)

                self.gpu_memory_slider = QSlider(Qt.Orientation.Horizontal)
                self.gpu_memory_slider.setRange(30, 95)
                self.gpu_memory_slider.setValue(int(self.hardware.optimizations['gpu_memory_fraction'] * 100))
                self.gpu_memory_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
                self.gpu_memory_slider.setTickInterval(10)

                self.gpu_memory_label = QLabel(f"{int(self.hardware.optimizations['gpu_memory_fraction'] * 100)}%")
                self.gpu_memory_label.setMinimumWidth(40)
                self.gpu_memory_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

                self.gpu_memory_slider.valueChanged.connect(self._update_vram_usage)

                gpu_layout = QHBoxLayout()
                gpu_layout.addWidget(self.gpu_memory_slider)
                gpu_layout.addWidget(self.gpu_memory_label)

                hw_layout.addLayout(gpu_layout, vram_row, 1)

            layout.addWidget(hw_group)

            # Informações detalhadas da GPU
            if self.hardware.info['cuda_functional']:
                gpu_group = QGroupBox("🎮 Informações da GPU")
                gpu_group_layout = QVBoxLayout(gpu_group)

                gpu_info = self.hardware.get_detailed_gpu_info()
                gpu_text = QTextEdit()
                gpu_text.setReadOnly(True)
                gpu_text.setMaximumHeight(150)

                primary_gpu = gpu_info['primary_gpu']
                gpu_details = f"""
🎯 GPU Primária: {primary_gpu['name']}
💾 VRAM: {primary_gpu['vram_total_gb']:.1f}GB total | {primary_gpu['vram_free_gb']:.1f}GB livre
🔧 Compute Capability: {primary_gpu['compute_capability']}
⚡ Score Performance: {primary_gpu['performance_score']:.2f}
🔢 Multiprocessors: {primary_gpu['multiprocessor_count']}

📊 Configurações Otimizadas:
   Modelo recomendado: {self.hardware.optimizations['recommended_model']}
   Batch size: {self.hardware.optimizations['batch_size']}
   Beam size: {self.hardware.optimizations['beam_size']}
   Compute type: {self.hardware.optimizations['compute_type']}
                """

                gpu_text.setPlainText(gpu_details.strip())
                gpu_group_layout.addWidget(gpu_text)

                # Botões de GPU
                gpu_buttons_layout = QHBoxLayout()

                optimize_gpu_btn = QPushButton("⚡ Otimizar GPU")
                optimize_gpu_btn.setToolTip("Limpar cache e otimizar memória da GPU")
                optimize_gpu_btn.clicked.connect(lambda: self.hardware.optimize_gpu_memory())
                gpu_buttons_layout.addWidget(optimize_gpu_btn)

                gpu_group_layout.addLayout(gpu_buttons_layout)
                layout.addWidget(gpu_group)

            # Configurações de cache
            cache_group = QGroupBox("Configurações de Cache")
            cache_layout_h = QHBoxLayout(cache_group)

            clear_cache_btn = QPushButton("🗑️ Limpar Cache de Modelos")
            clear_cache_btn.clicked.connect(self._clear_model_cache)
            cache_layout_h.addWidget(clear_cache_btn)

            clear_gpu_cache_btn = QPushButton("🧹 Limpar Cache GPU")
            clear_gpu_cache_btn.setEnabled(self.hardware.info['cuda_functional'])
            clear_gpu_cache_btn.clicked.connect(self._clear_gpu_cache)
            cache_layout_h.addWidget(clear_gpu_cache_btn)

            layout.addWidget(cache_group)

            # Informações do sistema
            info_group = QGroupBox("Informações do Sistema")
            info_layout_v = QVBoxLayout(info_group)

            info_text = QTextEdit()
            info_text.setReadOnly(True)
            info_text.setMaximumHeight(200)

            dep_manager = SmartDependencyManager()
            missing_deps = dep_manager.get_missing_dependencies()

            cuda_status = "❌ Não disponível"
            if self.hardware.info['cuda_available']:
                if self.hardware.info['cuda_functional']:
                    cuda_status = f"✅ Funcional ({self.hardware.info['cuda_devices']} GPU(s))"
                else:
                    cuda_status = "⚠️ Detectado mas não funcional"

            system_info = f"""
🖥️ Hardware:
   CPU: {self.hardware.info['cpu_count']} cores
   RAM: {self.hardware.info['memory_gb']:.1f} GB
   CUDA: {cuda_status}

⚙️ Otimizações Ativas:
   Dispositivo: {self.hardware.optimizations['device'].upper()}
   Workers: {self.hardware.optimizations['num_workers']}
   Tipo de cálculo: {self.hardware.optimizations['compute_type']}
   Modelo recomendado: {self.hardware.optimizations['recommended_model']}

📦 Dependências:
   Status: {'✅ Todas instaladas' if not missing_deps else f'❌ {len(missing_deps)} ausentes'}
   Ausentes: {', '.join(missing_deps) if missing_deps else 'Nenhuma'}
            """

            info_text.setPlainText(system_info.strip())
            info_layout_v.addWidget(info_text)

            layout.addWidget(info_group)

            # Configurações de Interface
            ui_group = QGroupBox("🌍 Idioma da Interface")
            ui_layout = QHBoxLayout(ui_group)
            ui_layout.addWidget(QLabel("Idioma:"))
            self.ui_language_combo = QComboBox()
            self.ui_language_combo.addItems(["pt - Português", "en - English", "es - Español"])
            self.ui_language_combo.setToolTip("Altera o idioma da interface (requer reiniciar)")
            ui_layout.addWidget(self.ui_language_combo)
            ui_layout.addStretch()
            layout.addWidget(ui_group)

            layout.addStretch()

            return tab

        def _create_status_bar(self):
            """Cria barra de status moderna"""
            status_bar = self.statusBar()
            # Status principal
            self.status_message = QLabel("Pronto")
            status_bar.addWidget(self.status_message)

            # Informações permanentes
            permanent_info = QLabel(f"V{self.config.version} | {self.hardware.get_device_info()}")
            status_bar.addPermanentWidget(permanent_info)

        def _create_batch_tab(self) -> QWidget:
            """Cria aba de processamento em lote"""
            self.batch_widget = BatchProcessorWidget(self.engine, self.diarization)
            self.batch_widget.item_opened.connect(self._open_batch_item)
            return self.batch_widget

        def _create_streaming_tab(self) -> QWidget:
            """Cria aba de streaming/microfone"""
            self.streaming_widget = StreamingWidget(self.engine)
            self.streaming_widget.transcription_ready.connect(self._on_streaming_transcription)
            return self.streaming_widget

        def _on_streaming_transcription(self, result: dict):
            """Recebe a transcrição do microfone, com tempos"""
            self._show_result(result, record_id=self._add_to_history(result))
            self.status_message.setText("Transcrição do microfone recebida")
            self.tabs.setCurrentIndex(0)

        def _open_batch_item(self, item):
            """Abre um resultado do lote para conferir e corrigir"""
            if item.record_id is None:
                item.record_id = self._add_to_history(item.result)
            self._show_result(item.result, record_id=item.record_id)
            self.tabs.setCurrentIndex(0)

        # ================================
        # EVENT CONNECTIONS (direct references, no findChildren)
        # ================================

        def _connect_events(self):
            """Configura eventos da interface usando referências diretas"""
            try:
                self.select_btn.clicked.connect(self.select_file)
                self.drop_label.file_dropped.connect(self._on_file_dropped)
                self.transcribe_btn.clicked.connect(self.start_transcription)
                self.cancel_btn.clicked.connect(self._cancel_transcription)
                self.copy_btn.clicked.connect(self._copy_text)
                self.save_btn.clicked.connect(self._save_file)
                self.export_btn.clicked.connect(self._export_file)
                self.search_btn.clicked.connect(self._toggle_search)
                self.clear_btn.clicked.connect(self._clear_transcription)
                self.search_input.textChanged.connect(self._on_search_text_changed)
                self.search_input.returnPressed.connect(self._search_next)
                self.analyze_btn.clicked.connect(self._start_analysis)
                self.refresh_ollama_btn.clicked.connect(self._refresh_ollama_models)
                self.chat_btn.clicked.connect(self._start_chat_with_ai)
                self.send_btn.clicked.connect(self._send_chat_message)
                self.chat_input.returnPressed.connect(self._send_chat_message)
                self.history_btn.clicked.connect(self._show_history)
                self.subtitle_btn.clicked.connect(self._subtitle_current_video)

                if self.preset_manager:
                    self.preset_combo.currentTextChanged.connect(self._on_preset_changed)

                # Novos eventos
                if TRANSLATOR_AVAILABLE and hasattr(self, 'translate_btn'):
                    self.translate_btn.clicked.connect(self._translate_transcription)

                if THEMES_AVAILABLE and hasattr(self, 'theme_btn'):
                    self.theme_btn.clicked.connect(self._toggle_theme)

                logger.info("Eventos da interface conectados com sucesso")

            except Exception as e:
                logger.error(f"Erro ao conectar eventos: {e}")

        # ================================
        # FILE HANDLING
        # ================================

        def select_file(self):
            """Seleciona arquivo de áudio/vídeo"""
            try:
                formats = ' '.join(f'*{ext}' for ext in self.config.supported_formats)
                filename, _ = QFileDialog.getOpenFileName(
                    self,
                    "Selecionar Arquivo de Áudio/Vídeo",
                    "",
                    f"Arquivos de Mídia ({formats});;Todos os arquivos (*.*)"
                )

                if filename:
                    self.current_file = filename
                    self.file_edit.setText(filename)
                    self.status_label.setText(f"Arquivo selecionado: {Path(filename).name}")
                    self.transcribe_btn.setEnabled(True)
                    logger.info(f"Arquivo selecionado: {filename}")

                    # Carregar no player de áudio
                    self._load_audio_player(filename)

            except Exception as e:
                logger.error(f"Erro ao selecionar arquivo: {e}")
                QMessageBox.critical(self, "Erro", f"Erro ao selecionar arquivo: {e}")

        def _on_file_dropped(self, file_path: str):
            """Processa arquivo arrastado e solto"""
            try:
                if not Path(file_path).exists():
                    QMessageBox.warning(self, "Aviso", "Arquivo não encontrado!")
                    return

                # Usar extensões centralizadas do config
                if not any(file_path.lower().endswith(ext) for ext in self.config.supported_formats):
                    QMessageBox.warning(self, "Aviso", "Formato de arquivo não suportado!")
                    return

                self.current_file = file_path
                self.file_edit.setText(file_path)
                self.status_label.setText(f"Arquivo recebido: {Path(file_path).name}")
                self.transcribe_btn.setEnabled(True)
                self.status_message.setText(f"✅ Arquivo carregado: {Path(file_path).name}")
                logger.info(f"Arquivo arrastado recebido: {file_path}")

                # Carregar no player de áudio
                self._load_audio_player(file_path)

            except Exception as e:
                logger.error(f"Erro ao processar arquivo arrastado: {e}")
                QMessageBox.critical(self, "Erro", f"Erro ao processar arquivo: {e}")

        # ================================
        # TRANSCRIPTION
        # ================================

        def _validate_audio_file(self, file_path: str) -> bool:
            """Confere se há áudio no arquivo antes de carregar o modelo"""
            try:
                probe_audio(file_path)
                return True
            except Exception as e:
                logger.warning(f"Validação do arquivo falhou: {e}")
                QMessageBox.warning(self, self.i18n.t("warning"), f"Não foi possível ler o áudio:\n{e}")
                return False

        def _build_options(self) -> TranscriptionOptions:
            """Junta as escolhas da tela e do preset"""
            preset = self._current_preset
            diarize = self.diarization_check.isChecked() and self.diarization.available
            return TranscriptionOptions(
                model=self.model_combo.currentText(),
                language=self.lang_combo.currentText(),
                beam_size=preset.beam_size if preset else None,
                best_of=preset.best_of if preset else None,
                vad_filter=preset.vad_filter if preset else True,
                vad_threshold=preset.vad_threshold if preset else 0.5,
                hotwords=self.hotwords_edit.text().strip(),
                diarize=diarize,
                num_speakers=self.speakers_spin.value() or None,
            )

        def _run_transcription(self, file_path: str, on_completed, on_error, on_cancelled):
            """Inicia a transcrição de um arquivo, avulso ou da fila"""
            self._flush_edits()
            self._load_audio_player(file_path)
            self.transcript.begin_live()
            self.options_btn.setChecked(False)
            self.progress_bar.setValue(0)

            thread = TranscriptionThread(file_path, self._build_options(), self.engine, self.diarization)
            self.transcription_thread = thread
            thread.progress.connect(self.progress_bar.setValue)
            thread.status.connect(self._update_status)
            thread.segment_ready.connect(self.transcript.append_live)
            thread.completed.connect(on_completed)
            thread.error.connect(on_error)
            thread.cancelled.connect(on_cancelled)

            self.transcribe_btn.setEnabled(False)
            self.transcribe_btn.setText("🔄 Transcrevendo...")
            self.queue_start_btn.setEnabled(False)
            self.cancel_btn.setEnabled(True)
            self.threads.start(thread)
            logger.info(f"Transcrição iniciada: {file_path}")

        def start_transcription(self):
            """Inicia transcrição do arquivo"""
            if self.transcription_thread is not None or self._queue_current is not None:
                return  # o atalho Ctrl+T não respeita o botão desativado
            if not self.current_file:
                QMessageBox.warning(self, "Aviso", "Selecione um arquivo primeiro!")
                return
            if not Path(self.current_file).exists():
                QMessageBox.critical(self, "Erro", "Arquivo não encontrado!")
                return
            if not self._validate_audio_file(self.current_file):
                return

            self._run_transcription(
                self.current_file,
                on_completed=self._transcription_finished,
                on_error=self._transcription_error,
                on_cancelled=self._transcription_cancelled,
            )

        def _cancel_transcription(self):
            """Pede o cancelamento. A tela só é liberada quando a thread parar."""
            if self.transcription_thread is not None:
                self.transcription_thread.cancel()
                self.cancel_btn.setEnabled(False)
                self.status_label.setText("Cancelando transcrição...")
            elif self._subtitle_worker is not None:
                self._subtitle_worker.cancel()
                self.cancel_btn.setEnabled(False)
                self.status_label.setText("Cancelando legenda...")

        def _transcription_cancelled(self):
            """Chamado quando a transcrição realmente parou"""
            self._restore_transcription_ui()
            self._restore_previous_result()
            self.progress_bar.setValue(0)
            self.status_label.setText("Transcrição cancelada pelo usuário")
            logger.info("Transcrição cancelada pelo usuário")

        def _restore_previous_result(self):
            """Volta a mostrar o que estava na tela antes de uma tentativa sem resultado"""
            if self.transcription_result:
                self.transcript.set_result(self.transcription_result)
            else:
                self.transcript.clear()

        def _restore_transcription_ui(self):
            """Restaura o estado da UI após transcrição"""
            self.transcription_thread = None
            self.transcribe_btn.setEnabled(True)
            self.transcribe_btn.setText(self.i18n.t("start_transcription"))
            self.queue_start_btn.setEnabled(True)
            self.cancel_btn.setEnabled(False)

        def _update_status(self, message):
            """Atualiza mensagem de status"""
            if self.cancel_btn.isEnabled():  # senão, está cancelando
                self.status_label.setText(message)
            logger.info(f"Status: {message}")

        def _show_result(self, result: dict, record_id=None):
            """Torna um resultado o conteúdo atual da tela"""
            self._flush_edits()
            self.transcription_result = result
            self._history_id = record_id
            self.transcript.set_result(result)
            self.options_btn.setChecked(False)
            self._on_search_text_changed(self.search_input.text())

        def _transcription_finished(self, result):
            """Chamado quando transcrição termina"""
            self._restore_transcription_ui()
            self._show_result(result, record_id=self._add_to_history(result))

            status_msg = f"Concluído em {result.get('processing_time', 0):.1f}s"
            if result.get('speaker_stats'):
                status_msg += f" | {len(result['speaker_stats'])} oradores detectados"
            if not result.get('text'):
                status_msg += " | Nenhuma fala detectada no áudio"
            self.status_label.setText(status_msg)
            logger.info(f"Transcrição concluída: {len(result['text'])} caracteres")

            if result.get('speaker_stats'):
                self._show_speaker_stats(result['speaker_stats'])
            if result.get('diarization_error'):
                QMessageBox.warning(
                    self, self.i18n.t("warning"),
                    f"{self.i18n.t('diarization_failed')}\n\n{result['diarization_error']}"
                )
            if self._wants_subtitle(result):
                self._embed_subtitle(result)

        def _show_speaker_stats(self, speaker_stats):
            """Exibe estatísticas dos oradores em um diálogo"""
            try:
                if not speaker_stats:
                    return

                stats_dialog = QDialog(self)
                stats_dialog.setWindowTitle("📊 Estatísticas dos Oradores")
                stats_dialog.setModal(False)
                stats_dialog.resize(500, 400)

                dlg_layout = QVBoxLayout(stats_dialog)

                table = QTableWidget()
                table.setColumnCount(5)
                table.setHorizontalHeaderLabels([
                    "Orador", "Segmentos", "Duração (min)", "Palavras", "Palavras/min"
                ])

                table.setRowCount(len(speaker_stats))
                for row, (speaker, stats) in enumerate(speaker_stats.items()):
                    table.setItem(row, 0, QTableWidgetItem(speaker))
                    table.setItem(row, 1, QTableWidgetItem(str(stats['segments_count'])))
                    table.setItem(row, 2, QTableWidgetItem(f"{stats['total_duration']/60:.1f}"))
                    table.setItem(row, 3, QTableWidgetItem(str(stats['total_words'])))
                    table.setItem(row, 4, QTableWidgetItem(f"{stats['words_per_minute']:.1f}"))

                table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
                dlg_layout.addWidget(table)

                close_btn = QPushButton("Fechar")
                close_btn.clicked.connect(stats_dialog.close)
                dlg_layout.addWidget(close_btn)

                stats_dialog.show()

            except Exception as e:
                logger.error(f"Erro ao mostrar estatísticas: {e}")

        def _transcription_error(self, error_msg):
            """Chamado quando há erro na transcrição"""
            self._restore_transcription_ui()
            self._restore_previous_result()
            self.status_label.setText("A transcrição falhou")
            QMessageBox.critical(self, "Erro na Transcrição", error_msg)

        # ================================
        # SUBTITLES
        # ================================

        @staticmethod
        def _result_file(result) -> str:
            """Arquivo de mídia que deu origem ao resultado"""
            return ((result or {}).get('source') or {}).get('file') or ''

        def _wants_subtitle(self, result: dict) -> bool:
            return bool(
                SUBTITLE_EMBEDDER_AVAILABLE
                and self.embed_subtitle_check.isChecked()
                and result.get('segments')
                and is_video_file(self._result_file(result))
            )

        def _subtitle_current_video(self):
            """Legenda o vídeo com a transcrição da tela, já corrigida ou traduzida"""
            result = self.transcription_result
            if not result or not result.get('segments'):
                QMessageBox.warning(self, "Aviso", "Faça uma transcrição primeiro!")
                return
            video = self._result_file(result)
            if not is_video_file(video) or not Path(video).exists():
                QMessageBox.warning(self, self.i18n.t("warning"), self.i18n.t("subtitle_not_video"))
                return
            self._flush_edits()
            self._embed_subtitle(result)

        def _embed_subtitle(self, result: dict, on_done=None):
            """
            Embute a legenda em segundo plano.

            on_done(erro, cancelado) substitui os avisos na tela, para não parar a fila.
            """
            burn_in = self.subtitle_mode_combo.currentData()

            def report(error: str, message: str = "", cancelled: bool = False):
                self._subtitle_worker = None
                self.subtitle_btn.setEnabled(True)
                self.cancel_btn.setEnabled(self.transcription_thread is not None)
                self.status_label.setText(error or "Legenda embutida com sucesso!")
                if on_done:
                    on_done(error, cancelled)
                elif cancelled:
                    return
                elif error:
                    QMessageBox.warning(self, "Erro ao Embutir Legenda", error)
                else:
                    QMessageBox.information(self, "Legenda Embutida", message)

            def finished(outcome):
                report(
                    "" if outcome.success else f"Não foi possível embutir a legenda:\n{outcome.error}",
                    f"Vídeo: {outcome.output_path}\nSRT: {outcome.srt_path}",
                )

            worker = FunctionWorker(lambda w: embed_subtitle_from_transcription(
                self._result_file(result), result, burn_in=burn_in,
                progress_callback=w.status.emit, is_cancelled=w.is_cancelled,
            ))
            worker.status.connect(self.status_label.setText)
            worker.succeeded.connect(finished)
            worker.failed.connect(lambda e: report(f"Não foi possível embutir a legenda:\n{e}"))
            worker.cancelled.connect(lambda: report("Legenda cancelada", cancelled=True))
            self._subtitle_worker = worker
            self.subtitle_btn.setEnabled(False)
            self.cancel_btn.setEnabled(True)
            self.threads.start(worker)

        # ================================
        # TEXT ACTIONS
        # ================================

        def _copy_text(self):
            """Copia texto para área de transferência"""
            try:
                text = self.transcript.text()
                if text:
                    QApplication.clipboard().setText(text)
                    self.status_label.setText("Texto copiado para área de transferência!")
                    logger.info("Texto copiado para área de transferência")
                else:
                    QMessageBox.warning(self, "Aviso", "Nenhum texto para copiar!")
            except Exception as e:
                logger.error(f"Erro ao copiar texto: {e}")

        def _clear_transcription(self):
            """Limpa a transcrição atual"""
            if self.transcription_thread is not None or not self.transcript.text():
                return

            reply = QMessageBox.question(
                self,
                "Confirmar",
                "Deseja limpar a transcrição atual?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

            self._flush_edits()
            self.transcript.clear()
            self.options_btn.setChecked(True)
            self.transcription_result = None
            self._history_id = None
            self.current_file = None
            self.file_edit.clear()
            self.progress_bar.setValue(0)
            self.status_label.setText("Transcrição limpa")
            logger.info("Transcrição limpa pelo usuário")

        def _save_file(self):
            """Salva resultado em arquivo"""
            try:
                text = self.transcript.text()
                if not text:
                    QMessageBox.warning(self, "Aviso", "Nenhum texto para salvar!")
                    return

                filename, _ = QFileDialog.getSaveFileName(
                    self,
                    "Salvar Transcrição",
                    f"{self._default_name()}.txt",
                    "Arquivo de Texto (*.txt);;Todos os arquivos (*.*)"
                )

                if filename:
                    Path(filename).write_text(text, encoding='utf-8')
                    self.status_label.setText(f"Arquivo salvo: {Path(filename).name}")
                    logger.info(f"Arquivo salvo: {filename}")

            except Exception as e:
                logger.error(f"Erro ao salvar arquivo: {e}")
                QMessageBox.critical(self, "Erro", f"Erro ao salvar arquivo: {e}")

        def _default_name(self) -> str:
            """Nome sugerido: o do áudio de origem"""
            source = self._result_file(self.transcription_result)
            stem = Path(source).stem if source else datetime.now().strftime('%Y%m%d_%H%M%S')
            return f"{stem}_transcricao"

        def _export_file(self):
            """Exporta a transcrição no formato e com as opções escolhidas"""
            result = self.transcription_result
            if not result or not result.get('text'):
                QMessageBox.warning(self, "Aviso", "Nenhuma transcrição para exportar!")
                return
            if not EXPORTERS_AVAILABLE:
                QMessageBox.critical(self, "Erro", "Módulo de exportação não disponível!")
                return

            dialog = ExportDialog(self.user_settings, bool(result.get('segments')), self)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            fmt = dialog.format()
            folder = self.user_settings.get_last_directory()
            filename, _ = QFileDialog.getSaveFileName(
                self, self.i18n.t("export_title"),
                str(Path(folder) / f"{self._default_name()}.{fmt}"),
                f"{fmt.upper()} (*.{fmt})"
            )
            if not filename:
                return

            outcome = get_export_manager().export(
                result, Path(filename), fmt, **dialog.options(self.transcript.interval())
            )
            if outcome.success:
                self.status_label.setText(f"Exportado: {Path(outcome.output_path).name}")
            else:
                QMessageBox.critical(self, "Erro", f"Falha na exportação: {outcome.error}")

        # ================================
        # ANALYSIS
        # ================================

        def _start_analysis(self):
            """Inicia análise da transcrição em thread separada"""
            try:
                if not self.transcription_result:
                    QMessageBox.warning(self, "Aviso", "Faça uma transcrição primeiro!")
                    return

                transcription_text = self.transcription_result.get('text', '')
                if not transcription_text.strip():
                    QMessageBox.warning(self, "Aviso", "Texto da transcrição está vazio!")
                    return

                # Coletar análises básicas selecionadas
                basic_analyses = []
                if self.sentiment_check.isChecked():
                    basic_analyses.append('sentiment')
                if self.entities_check.isChecked():
                    basic_analyses.append('entities')
                if self.keywords_check.isChecked():
                    basic_analyses.append('keywords')
                if self.summary_check.isChecked():
                    basic_analyses.append('summary')
                if self.topics_check.isChecked():
                    basic_analyses.append('topics')

                # Coletar tipos de análise Ollama selecionados
                ollama_types = []
                if self.use_ollama_check.isChecked():
                    if self.ollama_general_check.isChecked():
                        ollama_types.append('general')
                    if self.ollama_summary_check.isChecked():
                        ollama_types.append('summary')
                    if self.ollama_sentiment_check.isChecked():
                        ollama_types.append('sentiment')
                    if self.ollama_keywords_check.isChecked():
                        ollama_types.append('keywords')
                    if self.ollama_correction_check.isChecked():
                        ollama_types.append('correction')
                    if self.ollama_reasoning_check.isChecked():
                        ollama_types.append('reasoning')
                    if self.ollama_minutes_check.isChecked():
                        ollama_types.append('minutes')
                    if self.ollama_investigation_check.isChecked():
                        ollama_types.append('investigation')

                if not basic_analyses and not ollama_types:
                    QMessageBox.warning(self, "Aviso", "Selecione pelo menos uma opção de análise!")
                    return

                # Modelo Ollama selecionado
                selected_model = None
                if ollama_types:
                    model_text = self.ollama_model_combo.currentText()
                    if model_text != "Auto (Melhor Disponível)":
                        selected_model = model_text

                # Configurar progress dialog
                self.analysis_progress = QProgressDialog(
                    "Analisando transcrição com IA...", "Cancelar", 0, 100, self
                )
                self.analysis_progress.setWindowModality(Qt.WindowModality.WindowModal)
                self.analysis_progress.setAutoClose(False)
                self.analysis_progress.setAutoReset(False)
                self.analysis_progress.show()
                self.analysis_progress.setValue(5)

                # Desabilitar botão durante análise
                self.analyze_btn.setEnabled(False)

                # Iniciar thread de análise
                segments = self.transcription_result.get('segments')
                self.analysis_thread = AnalysisThread(
                    self.analyzer, transcription_text,
                    selected_model, ollama_types, basic_analyses,
                    timed_text=render(segments, MODE_PARAGRAPH) if segments else None,
                    segments=copy.deepcopy(segments),
                )
                self.analysis_thread.progress.connect(self.analysis_progress.setValue)
                self.analysis_thread.status.connect(
                    lambda msg: self.analysis_progress.setLabelText(msg)
                )
                self.analysis_thread.completed.connect(self._on_analysis_finished)
                self.analysis_thread.error.connect(self._on_analysis_error)
                self.analysis_progress.canceled.connect(self._on_analysis_canceled)
                self.threads.start(self.analysis_thread)

            except Exception as e:
                logger.error(f"Erro ao iniciar análise: {e}")
                QMessageBox.critical(self, "Erro", f"Erro durante análise: {str(e)}")

        def _on_analysis_finished(self, results):
            """Callback quando análise termina com sucesso"""
            self.analyze_btn.setEnabled(True)
            if hasattr(self, 'analysis_progress') and self.analysis_progress:
                self._close_analysis_progress()
            self._display_analysis_results(results)
            logger.info("Análise com IA concluída com sucesso")

        def _on_analysis_error(self, error_msg):
            """Callback quando análise falha"""
            self.analyze_btn.setEnabled(True)
            if hasattr(self, 'analysis_progress') and self.analysis_progress:
                self._close_analysis_progress()
            QMessageBox.critical(self, "Erro", f"Erro durante análise: {error_msg}")

        def _close_analysis_progress(self):
            """Fecha sem emitir 'canceled', que o QProgressDialog dispara ao ser fechado"""
            self.analysis_progress.canceled.disconnect(self._on_analysis_canceled)
            self.analysis_progress.close()

        def _on_analysis_canceled(self):
            """Pede o cancelamento; o resultado da etapa em andamento é descartado"""
            self.analysis_thread.cancel()
            self.analysis_thread.progress.disconnect()
            self.analysis_thread.status.disconnect()
            self.analyze_btn.setEnabled(True)
            logger.info("Análise cancelada pelo usuário")

        def _display_analysis_results(self, results: Dict[str, Any]):
            """Exibe resultados da análise em uma janela dedicada"""
            try:
                from speech_scribe.gui.analysis_dialog import AnalysisResultsDialog
                dialog = AnalysisResultsDialog(results, self, self.transcription_result)
                dialog.play_requested.connect(self._play_excerpt)
                dialog.exec()
                if self.audio_player:
                    self.audio_player.player.pause()
            except Exception as e:
                logger.error(f"Erro ao exibir resultados: {e}")
                QMessageBox.critical(self, "Erro", f"Erro ao exibir resultados: {str(e)}")

        # ================================
        # OLLAMA / CHAT
        # ================================

        def _check_ollama_status(self):
            """Consulta o Ollama em segundo plano: pode demorar vários segundos"""
            self.ollama_status.setText("Status: Verificando...")
            if not self.analyzer.ollama_available:
                self.ollama_status.setText("Status: ❌ Ollama não disponível")
                return

            manager = self.analyzer.ollama_analyzer.manager
            worker = FunctionWorker(
                lambda w: (manager.get_available_models(), manager.gpu_info, manager.get_model_gpu_status())
            )
            worker.succeeded.connect(self._show_ollama_status)
            worker.failed.connect(lambda e: self.ollama_status.setText("Status: ❌ Erro ao conectar"))
            self.threads.start(worker)

        def _show_ollama_status(self, info):
            """Preenche a lista de modelos e o status"""
            available_models, gpu_info, gpu_status = info
            if not available_models:
                self.ollama_status.setText("Status: ⚠️ Ollama desligado ou sem modelos")
                return

            auto = "Auto (Melhor Disponível)"
            selection = self.ollama_model_combo.currentText()
            if not selection or selection == auto:
                selection = self.user_settings.get_ollama_model()
            self.ollama_model_combo.clear()
            self.ollama_model_combo.addItems([auto, *available_models])
            index = self.ollama_model_combo.findText(selection)
            if index >= 0:
                self.ollama_model_combo.setCurrentIndex(index)

            status = f"Status: ✅ {len(available_models)} modelo(s)"
            if gpu_info:
                status += f" | GPU: {gpu_info['name']} ({gpu_info['vram_total_gb']:.0f}GB)"
            if gpu_status.get("loaded"):
                status += f" | {gpu_status.get('processor', '')} | ctx={gpu_status.get('context_length', '?')}"
            self.ollama_status.setText(status)
            logger.info(f"Ollama: {', '.join(available_models)}")

        def _refresh_ollama_models(self):
            """Atualiza lista de modelos Ollama"""
            self._check_ollama_status()

        def _start_chat_with_ai(self):
            """Inicia chat com IA sobre a transcrição"""
            try:
                if not self.transcription_result:
                    QMessageBox.warning(self, "Aviso", "Nenhuma transcrição disponível para chat!")
                    return

                transcription_text = self.transcription_result.get('text', '')
                if not transcription_text.strip():
                    QMessageBox.warning(self, "Aviso", "Texto da transcrição está vazio!")
                    return

                is_visible = self.chat_widget.isVisible()
                self.chat_widget.setVisible(not is_visible)

                if not is_visible:
                    self.chat_history.append("🤖 Chat iniciado! Faça perguntas sobre a transcrição.")
                    self.chat_input.setFocus()

            except Exception as e:
                logger.error(f"Erro ao iniciar chat: {e}")
                QMessageBox.critical(self, "Erro", f"Erro ao iniciar chat: {str(e)}")

        def _send_chat_message(self):
            """Envia a pergunta ao Ollama em segundo plano"""
            question = self.chat_input.text().strip()
            if not question or self._chat_worker is not None:
                return
            self.chat_input.clear()
            self.chat_history.append(f"👤 Você: {question}")

            text = (self.transcription_result or {}).get('text', '')
            if not text.strip():
                self.chat_history.append("🤖 IA: Nenhuma transcrição disponível.")
                return
            if not self.analyzer.ollama_available:
                self.chat_history.append("🤖 IA: Ollama não está disponível. Instale e configure o Ollama.")
                return

            model = self.ollama_model_combo.currentText()
            model = None if model == "Auto (Melhor Disponível)" else model
            self.chat_history.append("🤖 IA: Pensando...")
            self.send_btn.setEnabled(False)

            def answer(response: str):
                self._chat_worker = None
                self.send_btn.setEnabled(True)
                self._remove_last_chat_line()
                self.chat_history.append(f"🤖 IA: {response}")
                scrollbar = self.chat_history.verticalScrollBar()
                scrollbar.setValue(scrollbar.maximum())

            worker = FunctionWorker(lambda w: self.analyzer.chat_with_ollama(
                text, question, model, is_cancelled=w.is_cancelled
            ))
            worker.succeeded.connect(answer)
            worker.failed.connect(lambda e: answer(f"Erro ao processar pergunta: {e}"))
            self._chat_worker = worker
            self.threads.start(worker)

        def _remove_last_chat_line(self):
            """Remove a última linha do chat (indicador de carregamento)"""
            cursor = self.chat_history.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            cursor.select(QTextCursor.SelectionType.LineUnderCursor)
            cursor.removeSelectedText()
            cursor.deletePreviousChar()

        # ================================
        # SEARCH
        # ================================

        def _toggle_search(self):
            """Alterna visibilidade do widget de busca"""
            if self.search_widget.isVisible():
                self._close_search()
            else:
                self.search_widget.show()
                self.search_input.setFocus()
                self.search_input.selectAll()

        def _on_search_text_changed(self, query: str):
            """Busca no que está na tela: linhas da tabela ou texto corrido"""
            self.search_matches = self.transcript.find(query)
            self.current_search_index = 0 if self.search_matches else -1
            self.search_results_label.setText(
                f"1/{len(self.search_matches)}" if self.search_matches else "0/0"
            )
            if self.search_matches:
                self._goto_match(0, len(query))

        def _search_next(self):
            """Vai para próxima ocorrência"""
            if self.search_matches:
                self.current_search_index = (self.current_search_index + 1) % len(self.search_matches)
                self._goto_match(self.current_search_index, len(self.search_input.text()))
                self.search_results_label.setText(
                    f"{self.current_search_index + 1}/{len(self.search_matches)}"
                )

        def _search_prev(self):
            """Vai para ocorrência anterior"""
            if self.search_matches:
                self.current_search_index = (self.current_search_index - 1) % len(self.search_matches)
                self._goto_match(self.current_search_index, len(self.search_input.text()))
                self.search_results_label.setText(
                    f"{self.current_search_index + 1}/{len(self.search_matches)}"
                )

        def _goto_match(self, index: int, query_len: int):
            """Vai para uma ocorrência específica"""
            if 0 <= index < len(self.search_matches):
                self.transcript.go_to_match(self.search_matches[index], query_len)

        def _close_search(self):
            """Fecha widget de busca"""
            self.search_widget.hide()
            self.search_input.clear()
            self.search_matches.clear()
            self.current_search_index = -1
            self.search_results_label.setText("0/0")

        # ================================
        # SHORTCUTS
        # ================================

        def _setup_shortcuts(self):
            """Configura atalhos de teclado"""
            try:
                QShortcut(QKeySequence("Ctrl+O"), self, self.select_file)
                QShortcut(QKeySequence("Ctrl+S"), self, self._save_file)
                QShortcut(QKeySequence("Ctrl+T"), self, self.start_transcription)
                QShortcut(QKeySequence("Ctrl+F"), self, self._toggle_search)
                QShortcut(QKeySequence("Ctrl+H"), self, self._show_history)
                QShortcut(QKeySequence("Ctrl+E"), self, self._export_file)
                QShortcut(QKeySequence("Escape"), self, self._close_search)
                QShortcut(QKeySequence("F3"), self, self._search_next)
                QShortcut(QKeySequence("Shift+F3"), self, self._search_prev)
                if self.audio_player:
                    # Teclas usuais de degravação: funcionam sem sair do texto
                    QShortcut(QKeySequence("F7"), self, lambda: self.audio_player.skip(-5000))
                    QShortcut(QKeySequence("F8"), self, self.audio_player.toggle_play)
                    QShortcut(QKeySequence("F9"), self, lambda: self.audio_player.skip(5000))
                logger.info("Atalhos de teclado configurados")
            except Exception as e:
                logger.error(f"Erro ao configurar atalhos: {e}")

        # ================================
        # PRESETS
        # ================================

        def _on_preset_changed(self, preset_name: str):
            """Aplica configurações do preset selecionado"""
            try:
                if not self.preset_manager:
                    return

                preset = self.preset_manager.get_by_name(preset_name)
                if preset:
                    model_index = self.model_combo.findText(preset.model)
                    if model_index >= 0:
                        self.model_combo.setCurrentIndex(model_index)

                    # "auto" no preset não desfaz o idioma escolhido pelo usuário
                    lang_index = self.lang_combo.findText(preset.language)
                    if lang_index >= 0 and preset.language != "auto":
                        self.lang_combo.setCurrentIndex(lang_index)

                    if preset.diarize is not None and self.diarization.available:
                        self.diarization_check.setChecked(preset.diarize)

                    self._current_preset = preset
                    logger.info(f"Preset aplicado: {preset_name}")
                    self.preset_combo.setToolTip(preset.description)
                    self.status_label.setText(f"{preset_name}: {preset.description}")

            except Exception as e:
                logger.error(f"Erro ao aplicar preset: {e}")

        # ================================
        # HISTORY
        # ================================

        def _show_history(self):
            """Mostra diálogo de histórico"""
            try:
                if not self.history:
                    QMessageBox.information(self, "Info", "Histórico não disponível")
                    return

                from speech_scribe.gui.enhancements import HistoryDialog
                dialog = HistoryDialog(self.history, self)
                dialog.record_selected.connect(self._load_from_history)
                dialog.exec()

            except Exception as e:
                logger.error(f"Erro ao mostrar histórico: {e}")
                QMessageBox.warning(self, "Erro", f"Erro ao abrir histórico: {e}")

        def _load_from_history(self, record):
            """Carrega transcrição do histórico, com tempos quando houver"""
            if self.transcription_thread is not None:
                self.status_label.setText("Aguarde o fim da transcrição em andamento")
                return
            try:
                result = self.history.get_result(record.id) or {
                    'text': record.text,
                    'language': record.language,
                    'model_used': record.model,
                    'duration': record.duration_seconds,
                    'source': {'file': record.file_path},
                }
                self._show_result(result, record_id=record.id)
                self.current_file = self._result_file(result)
                self.file_edit.setText(self.current_file)
                if Path(self.current_file).is_file():
                    self._load_audio_player(self.current_file)
                    self.status_label.setText(f"Carregado do histórico: {record.file_name}")
                else:
                    self.status_label.setText(f"{self.i18n.t('audio_missing')} {self.current_file}")
                logger.info(f"Transcrição carregada do histórico: {record.file_name}")
            except Exception as e:
                logger.error(f"Erro ao carregar do histórico: {e}")
                QMessageBox.critical(self, "Erro", f"Erro ao carregar do histórico: {e}")

        def _add_to_history(self, result: dict):
            """Salva transcrição no histórico. Retorna o id do registro, ou None."""
            if not self.history or not result.get('text'):
                return None
            language = result.get('language') or ''
            if result.get('translated_to'):
                language += f"→{result['translated_to']}"
            try:
                return self.history.add(
                    file_path=self._result_file(result),
                    text=result['text'],
                    language=language,
                    model=result.get('model_used', ''),
                    duration_seconds=result.get('duration', 0),
                    processing_time=result.get('processing_time', 0),
                    result=result,
                )
            except Exception as e:
                logger.error(f"Erro ao salvar no histórico: {e}")
                self.status_message.setText("⚠️ Não foi possível salvar no histórico")
                return None

        def _flush_edits(self):
            """Grava já o que estiver pendente. Chamado antes de trocar ou fechar a transcrição."""
            self.transcript.commit_editor()
            if self._save_timer.isActive():
                self._save_timer.stop()
                self._save_edits()

        def _save_edits(self):
            """Grava as correções no registro atual do histórico"""
            if not self.history or self._history_id is None or not self.transcription_result:
                return
            try:
                saved = self.history.update(self._history_id, self.transcription_result)
            except Exception as e:
                logger.error(f"Erro ao salvar correções: {e}")
                saved = False
            self.status_message.setText(
                "Correções salvas no histórico" if saved
                else "⚠️ Correções não salvas no histórico. Use Exportar para guardá-las."
            )

        # ================================
        # SETTINGS ACTIONS
        # ================================

        def _on_device_changed(self, device: str):
            """Escolhe onde transcrever. Vale para a próxima transcrição."""
            self.hardware.optimizations['device'] = self._auto_device if device == "auto" else device
            self.status_message.setText(f"Dispositivo: {self.hardware.optimizations['device'].upper()}")

        def _on_workers_changed(self, workers: int):
            """Altera o número de workers. Vale para a próxima transcrição."""
            self.hardware.optimizations['num_workers'] = workers

        def _on_gpu_device_changed(self, _index: int):
            """Altera a GPU utilizada para transcrição"""
            gpu_list = self.hardware.info.get('gpu_info', [])
            device_index = self.gpu_device_combo.currentData()
            if device_index == -1:
                device_index = max(gpu_list, key=lambda x: x['performance_score'])['id']
            self.hardware.optimizations['device_index'] = device_index
            gpu_name = next((g['name'] for g in gpu_list if g['id'] == device_index), "?")
            self.status_message.setText(f"GPU selecionada: {gpu_name}")
            logger.info(f"GPU alterada para device_index={device_index} ({gpu_name})")

        def _update_vram_usage(self, value):
            """Atualiza o uso de VRAM em tempo real"""
            try:
                if hasattr(self, 'gpu_memory_label'):
                    self.gpu_memory_label.setText(f"{value}%")

                memory_fraction = value / 100.0
                self.hardware.optimizations['gpu_memory_fraction'] = memory_fraction

                if self.hardware.info['cuda_functional']:
                    try:
                        self.hardware.optimize_gpu_memory()
                        logger.info(f"VRAM atualizada para {value}% ({memory_fraction:.2f})")
                        self.status_label.setText(f"VRAM configurada para {value}%")
                    except Exception as gpu_error:
                        logger.warning(f"Erro ao aplicar nova configuração de VRAM: {gpu_error}")

            except Exception as e:
                logger.error(f"Erro ao atualizar VRAM: {e}")

        def _clear_model_cache(self):
            """Limpa cache de modelos"""
            try:
                self.engine.clear_models()
                self.status_message.setText("Cache de modelos limpo")
                logger.info("Cache de modelos limpo")
            except Exception as e:
                logger.error(f"Erro ao limpar cache: {e}")

        def _clear_gpu_cache(self):
            """Limpa cache da GPU"""
            try:
                import torch
                torch.cuda.empty_cache()
                self.status_message.setText("Cache da GPU limpo")
                logger.info("Cache da GPU limpo")
            except Exception as e:
                logger.error(f"Erro ao limpar cache GPU: {e}")

        def _confirm_translation(self) -> bool:
            """Avisa que o texto sai do computador"""
            if self.user_settings.get_translation_accepted():
                return True
            box = QMessageBox(
                QMessageBox.Icon.Warning, self.i18n.t("warning"), self.i18n.t("translate_privacy"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, self
            )
            box.setDefaultButton(QMessageBox.StandardButton.No)
            box.setCheckBox(QCheckBox(self.i18n.t("dont_ask_again")))
            accepted = box.exec() == QMessageBox.StandardButton.Yes
            if accepted and box.checkBox().isChecked():
                self.user_settings.set_translation_accepted(True)
            return accepted

        def _translate_transcription(self):
            """Traduz frase por frase, mantendo tempos e oradores"""
            if not self.translator or not self.translator.available:
                QMessageBox.warning(self, "Aviso", "Módulo de tradução não disponível!")
                return
            result = self.transcription_result
            if not result or not result.get('text'):
                QMessageBox.warning(self, "Aviso", "Nenhuma transcrição para traduzir!")
                return
            if not self._confirm_translation():
                return

            language_names = [f"{code} - {name}" for code, name in SUPPORTED_LANGUAGES.items()]
            selected, ok = QInputDialog.getItem(
                self, "Traduzir Transcrição", "Selecione o idioma de destino:", language_names, 0, False
            )
            if not ok or not selected:
                return
            target_lang = selected.split(' - ')[0]

            progress = QProgressDialog("Traduzindo...", "Cancelar", 0, 0, self)
            progress.setWindowModality(Qt.WindowModality.WindowModal)
            progress.setMinimumDuration(0)

            def translate(worker):
                def on_progress(done, total):
                    if worker.is_cancelled():
                        raise TranscriptionCancelled()
                    worker.status.emit(f"Traduzindo... {done} de {total} frases")
                return self.translator.translate_result(result, target_lang, on_progress)

            def finished(translated):
                progress.canceled.disconnect()
                progress.close()
                # A tradução é um registro próprio: o original continua no histórico
                self._show_result(translated, record_id=self._add_to_history(translated))
                name = SUPPORTED_LANGUAGES.get(target_lang, target_lang)
                self.status_message.setText(f"Traduzido para {name}. O original está no histórico.")

            def failed(error):
                progress.canceled.disconnect()
                progress.close()
                QMessageBox.critical(self, "Erro", f"Erro na tradução: {error}")

            worker = FunctionWorker(translate)
            worker.status.connect(progress.setLabelText)
            worker.succeeded.connect(finished)
            worker.failed.connect(failed)
            progress.canceled.connect(worker.cancel)
            progress.show()
            self.threads.start(worker)

        def _toggle_theme(self):
            """Alterna entre tema claro e escuro"""
            if self.theme_manager:
                self._apply_theme('light' if self.current_theme == 'dark' else 'dark')
                self.status_message.setText(f"Tema alterado para {self.current_theme}")
                logger.info(f"Tema alterado para {self.current_theme}")

        def _apply_theme(self, theme: str):
            """Aplica o tema na janela e no botão"""
            self.theme_manager.set_theme(theme)
            self.current_theme = theme
            self.setStyleSheet(self.theme_manager.get_stylesheet(theme))
            self.theme_btn.setText(self.i18n.t("theme_light" if theme == 'dark' else "theme_dark"))

        # ================================
        # TRANSCRIPTION QUEUE
        # ================================

        def _toggle_queue(self):
            """Alterna visibilidade da fila de transcrição"""
            self.queue_widget.setVisible(not self.queue_widget.isVisible())

        def _queue_add_files(self):
            """Adiciona arquivos à fila"""
            formats = ' '.join(f'*{ext}' for ext in self.config.supported_formats)
            files, _ = QFileDialog.getOpenFileNames(
                self, "Adicionar à Fila", "",
                f"Arquivos de Mídia ({formats});;Todos os arquivos (*.*)"
            )
            known = {item['path'] for item in self._queue_items}
            self._queue_items += [
                {'path': f, 'icon': '⏳', 'error': '', 'record_id': None} for f in files if f not in known
            ]
            self._queue_refresh()

        def _queue_refresh(self):
            """Redesenha a lista a partir do estado de cada item"""
            self.queue_list.clear()
            for item in self._queue_items:
                self.queue_list.addItem(f"{item['icon']} {Path(item['path']).name}")
                self.queue_list.item(self.queue_list.count() - 1).setToolTip(item['error'] or item['path'])
            count = len(self._queue_items)
            self.queue_btn.setText(f"📋 Fila ({count})" if count else "📋 Fila")

        def _queue_clear(self):
            """Limpa a fila"""
            self._queue_items.clear()
            self._queue_refresh()

        def _queue_start(self):
            """Processa, um por vez, os itens que ainda não foram transcritos"""
            if self.transcription_thread is not None or self._queue_current is not None:
                return
            for item in self._queue_items:
                if item['icon'] == '❌':  # nova tentativa
                    item.update(icon='⏳', error='')
            if not any(item['icon'] == '⏳' for item in self._queue_items):
                QMessageBox.warning(self, "Aviso", "Não há arquivos pendentes na fila!")
                return
            self.queue_add_btn.setEnabled(False)
            self.queue_clear_btn.setEnabled(False)
            self._queue_process_next()

        def _queue_process_next(self):
            """Processa o próximo item pendente, ou encerra a fila"""
            item = next((i for i in self._queue_items if i['icon'] == '⏳'), None)
            if item is None:
                self._queue_finish()
                return

            item['icon'] = '🔄'
            self._queue_current = item
            self._queue_refresh()
            self.current_file = item['path']
            self.file_edit.setText(item['path'])
            self._run_transcription(
                item['path'],
                on_completed=self._queue_on_finished,
                on_error=self._queue_on_error,
                on_cancelled=self._queue_on_cancelled,
            )

        def _queue_on_finished(self, result):
            """Guarda o resultado e segue, sem abrir diálogos que parariam a fila"""
            item = self._queue_current
            self._restore_transcription_ui()
            item['record_id'] = self._add_to_history(result)
            item['error'] = result.get('diarization_error', '')
            self._show_result(result, record_id=item['record_id'])

            def advance(subtitle_error: str = "", cancelled: bool = False):
                item['error'] = "\n".join(filter(None, [item['error'], subtitle_error]))
                item['icon'] = '⚠️' if item['error'] else '✅'
                if cancelled:
                    self._queue_finish(cancelled=True)
                else:
                    self._queue_process_next()

            if self._wants_subtitle(result):
                self.transcribe_btn.setEnabled(False)
                self.queue_start_btn.setEnabled(False)
                self._embed_subtitle(result, on_done=advance)
            else:
                advance()

        def _queue_on_error(self, error_msg):
            """Marca a falha e continua com o próximo"""
            self._queue_current.update(icon='❌', error=error_msg)
            self._restore_transcription_ui()
            self._queue_process_next()

        def _queue_on_cancelled(self):
            """Para a fila. O item interrompido volta a ficar pendente."""
            self._queue_current['icon'] = '⏳'
            self._transcription_cancelled()
            self._queue_finish(cancelled=True)

        def _queue_finish(self, cancelled: bool = False):
            """Libera a tela e mostra um único resumo"""
            self._queue_current = None
            self._restore_transcription_ui()
            self._restore_previous_result()
            self.queue_add_btn.setEnabled(True)
            self.queue_clear_btn.setEnabled(True)
            self._queue_refresh()

            done = sum(item['icon'] in ('✅', '⚠️') for item in self._queue_items)
            title = "Fila Cancelada" if cancelled else "Fila Concluída"
            lines = [f"{done} de {len(self._queue_items)} arquivos transcritos e salvos no histórico."]
            lines += [
                f"{item['icon']} {Path(item['path']).name}: {item['error']}"
                for item in self._queue_items if item['error']
            ]
            self.status_label.setText(f"{title}: {lines[0]}")
            QMessageBox.information(self, title, "\n".join(lines))

        def _queue_open_item(self, list_item):
            """Abre a transcrição de um item concluído"""
            record_id = self._queue_items[self.queue_list.row(list_item)]['record_id']
            record = self.history.get(record_id) if self.history and record_id is not None else None
            if record:
                self._load_from_history(record)

        def _check_for_updates(self):
            """Verifica se há atualizações disponíveis (em thread separada)"""
            def _on_update_found(update_info):
                msg = get_update_message(update_info)
                self.status_message.setText(f"🆕 Nova versão: v{update_info['new_version']}")
                QMessageBox.information(self, "Atualização Disponível", msg)

            self._update_checker = UpdateChecker()
            self._update_checker.update_found.connect(_on_update_found)
            self.threads.start(self._update_checker)

        def _load_audio_player(self, file_path: str):
            """Carrega arquivo no player de áudio e waveform"""
            if file_path == self._player_file:
                return
            self._player_file = file_path
            if self.audio_player:
                self.audio_player.on_position_changed_callback = self._sync_position
                self.audio_player.load_file(file_path)
            if self.waveform:
                self.waveform.load_file(file_path)

        def _sync_position(self, seconds: float):
            """Acompanha a reprodução na forma de onda e na transcrição"""
            if self.waveform:
                self.waveform.set_position(seconds)
            if self._player_file == self._result_file(self.transcription_result):
                self.transcript.highlight_time(seconds)

        def _seek_in_result(self, seconds: float):
            """Leva o player ao trecho clicado, abrindo o áudio desta transcrição se for outro"""
            source = self._result_file(self.transcription_result)
            if not self.audio_player or not source:
                return
            if source != self._player_file:
                if not Path(source).is_file():
                    self.status_message.setText(f"{self.i18n.t('audio_missing')} {source}")
                    return
                self._load_audio_player(source)
            self.audio_player.seek_to_time(seconds)

        def _play_excerpt(self, start: float, end: float):
            """Toca só o trecho citado na análise"""
            self._seek_in_result(start)
            if self.audio_player and self._player_file == self._result_file(self.transcription_result):
                self.audio_player.play_range(start, end)

        def _on_waveform_clicked(self, seconds: float):
            """Quando o usuário clica no waveform, pula para a posição"""
            if self.audio_player:
                self.audio_player.seek_to_time(seconds)

        # ================================
        # USER SETTINGS PERSISTENCE
        # ================================

        def _restore_user_settings(self):
            """Restaura configurações do usuário da sessão anterior"""
            try:
                s = self.user_settings

                # Preset primeiro: ele troca o modelo e o idioma, que vêm a seguir
                if self.preset_manager:
                    preset_idx = self.preset_combo.findText(s.get_preset())
                    if preset_idx >= 0:
                        self.preset_combo.setCurrentIndex(preset_idx)
                    self._current_preset = self.preset_manager.get_by_name(self.preset_combo.currentText())

                # Modelo
                model_idx = self.model_combo.findText(s.get_model())
                if model_idx >= 0:
                    self.model_combo.setCurrentIndex(model_idx)

                # Idioma
                lang_idx = self.lang_combo.findText(s.get_language())
                if lang_idx >= 0:
                    self.lang_combo.setCurrentIndex(lang_idx)

                self.hotwords_edit.setText(s.get_hotwords())
                self.transcript.interval_spin.setValue(s.get_interval())
                self.transcript.set_mode(s.get_view_mode())
                self.subtitle_mode_combo.setCurrentIndex(0 if s.get_burn_subtitles() else 1)

                # Hardware
                self.device_combo.setCurrentText(s.get_gpu_device())
                if s.get_workers():
                    self.workers_spin.setValue(s.get_workers())
                if hasattr(self, 'gpu_device_combo'):
                    self.gpu_device_combo.setCurrentIndex(
                        max(0, self.gpu_device_combo.findData(s.get_gpu_index()))
                    )
                if hasattr(self, 'gpu_memory_slider') and s.has_vram_fraction():
                    self.gpu_memory_slider.setValue(s.get_vram_fraction())

                # Diarização
                if self.diarization.available:
                    self.diarization_check.setChecked(s.get_diarization_enabled())

                # Volume do player
                if self.audio_player:
                    self.audio_player.volume_slider.setValue(s.get_volume())

                # Tema
                if THEMES_AVAILABLE and self.theme_manager:
                    self._apply_theme('dark' if s.get_theme() == 'dark' else 'light')

                # Geometria da janela
                geometry = s.get_window_geometry()
                if geometry:
                    self.restoreGeometry(geometry)

                # Idioma da interface
                saved_lang = s.get_interface_language()
                lang_map = {"pt": 0, "en": 1, "es": 2}
                if saved_lang in lang_map and hasattr(self, 'ui_language_combo'):
                    self.ui_language_combo.setCurrentIndex(lang_map[saved_lang])

                logger.info("Configurações do usuário restauradas")

            except Exception as e:
                logger.warning(f"Erro ao restaurar configurações: {e}")

        def _save_user_settings(self):
            """Salva configurações do usuário para próxima sessão"""
            try:
                s = self.user_settings

                s.set_model(self.model_combo.currentText())
                s.set_language(self.lang_combo.currentText())
                s.set_preset(self.preset_combo.currentText())
                s.set_diarization_enabled(self.diarization_check.isChecked())
                s.set_theme(self.current_theme)
                s.set_hotwords(self.hotwords_edit.text().strip())
                s.set_interval(self.transcript.interval())
                s.set_view_mode(self.transcript.mode())
                s.set_burn_subtitles(self.subtitle_mode_combo.currentData())

                s.set_gpu_device(self.device_combo.currentText())
                s.set_workers(self.workers_spin.value())
                if hasattr(self, 'gpu_device_combo'):
                    s.set_gpu_index(self.gpu_device_combo.currentData())
                if hasattr(self, 'gpu_memory_slider'):
                    s.set_vram_fraction(self.gpu_memory_slider.value())

                if self.audio_player:
                    s.set_volume(self.audio_player.volume_slider.value())

                s.set_window_geometry(self.saveGeometry())

                if self.current_file:
                    s.set_last_directory(str(Path(self.current_file).parent))

                s.set_ollama_model(self.ollama_model_combo.currentText())

                # Idioma da interface
                if hasattr(self, 'ui_language_combo'):
                    lang_text = self.ui_language_combo.currentText()
                    lang_code = lang_text.split(" - ")[0] if " - " in lang_text else "pt"
                    s.set_interface_language(lang_code)

                s.sync()
                logger.info("Configurações do usuário salvas")

            except Exception as e:
                logger.warning(f"Erro ao salvar configurações: {e}")

        def closeEvent(self, event):
            """Salva correções e preferências; confirma se há trabalho em andamento"""
            batch_running = BATCH_AVAILABLE and self.batch_widget.cancel_btn.isEnabled()
            if self.transcription_thread is not None or self._subtitle_worker is not None or batch_running:
                reply = QMessageBox.question(
                    self, self.i18n.t("confirm"),
                    "Há um processamento em andamento.\nDeseja cancelar e sair?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No
                )
                if reply == QMessageBox.StandardButton.No:
                    event.ignore()
                    return

            self._flush_edits()
            self._save_user_settings()
            if self.audio_player:
                self.audio_player.stop()
                self.audio_player.player.setSource(QUrl())  # libera o arquivo
            self.threads.stop_all()
            if self.waveform:
                self.waveform.threads.stop_all()
            if BATCH_AVAILABLE:
                self.batch_widget.threads.stop_all()
            if STREAMING_AVAILABLE:
                self.streaming_widget.cleanup()
            super().closeEvent(event)

    class UpdateChecker(QThread):
        """Thread para verificação de atualizações em background"""
        update_found = pyqtSignal(dict)

        def run(self):
            try:
                version_url = os.environ.get("SPEECH_SCRIBE_VERSION_URL", "")
                update_info = check_for_updates(version_url)
                if update_info:
                    self.update_found.emit(update_info)
            except Exception as e:
                logger.debug(f"Verificação de atualização ignorada: {e}")


else:
    class SpeechScribeProV3:
        """Stub class - PyQt6 não disponível"""
        def __init__(self):
            raise ImportError("PyQt6 não está disponível. Instale com: pip install PyQt6")

        def show(self):
            pass


__all__ = ['SpeechScribeProV3']
