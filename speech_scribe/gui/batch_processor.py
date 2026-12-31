#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
📦 Batch Processor - Speech Scribe Pro V3
Processamento em lote de múltiplos arquivos
"""

from pathlib import Path

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from speech_scribe.core.config import LANGUAGES, WHISPER_MODELS, AppConfig
from speech_scribe.core.exceptions import TranscriptionCancelled
from speech_scribe.core.exporters import get_export_manager
from speech_scribe.core.i18n import get_i18n
from speech_scribe.core.timed_text import render
from speech_scribe.core.transcription import TranscriptionOptions
from speech_scribe.gui.export_dialog import csv_delimiter
from speech_scribe.gui.threads import ThreadKeeper
from speech_scribe.utils.files import unique_path
from speech_scribe.utils.logger import logger


class DropListWidget(QListWidget):
    """QListWidget com suporte a drag & drop de arquivos"""
    files_dropped = pyqtSignal(list)  # Lista de caminhos de arquivos

    def __init__(self, supported_formats, parent=None):
        super().__init__(parent)
        self.supported_formats = supported_formats
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            paths = []
            for url in event.mimeData().urls():
                if url.isLocalFile():
                    file_path = url.toLocalFile()
                    p = Path(file_path)
                    if p.is_file() and any(file_path.lower().endswith(ext) for ext in self.supported_formats):
                        paths.append(file_path)
                    elif p.is_dir():
                        for ext in self.supported_formats:
                            for f in p.glob(f"*{ext}"):
                                paths.append(str(f))
            if paths:
                self.files_dropped.emit(paths)
                event.acceptProposedAction()
                return
        event.ignore()


class BatchItem:
    """Representa um item na fila de processamento"""
    def __init__(self, file_path: str):
        self.file_path = file_path
        self.status = "pending"  # pending, processing, completed, error
        self.progress = 0
        self.result = None
        self.error = None
        self.record_id = None  # registro no histórico, depois de aberto para conferir

    @property
    def filename(self) -> str:
        return Path(self.file_path).name


class BatchWorker(QThread):
    """Worker thread para processamento em lote. Os sinais levam o próprio item."""
    item_started = pyqtSignal(object)
    item_progress = pyqtSignal(object, int)
    item_completed = pyqtSignal(object, dict)
    item_error = pyqtSignal(object, str)
    batch_completed = pyqtSignal()

    def __init__(self, items: list, engine, options: TranscriptionOptions, diarization=None):
        super().__init__()
        self.items = items
        self.engine = engine
        self.options = options
        self.diarization = diarization
        self._is_cancelled = False

    def run(self):
        """Processa os itens um a um. O modelo fica em cache no engine."""
        for item in self.items:
            if self._is_cancelled:
                break
            self.item_started.emit(item)
            try:
                result = self.engine.transcribe(
                    item.file_path,
                    self.options,
                    diarizer=self.diarization,
                    on_progress=lambda value, item=item: self.item_progress.emit(item, value),
                    is_cancelled=lambda: self._is_cancelled,
                )
            except TranscriptionCancelled:
                break
            except Exception as e:
                self.item_error.emit(item, str(e))
            else:
                self.item_completed.emit(item, result)

        self.batch_completed.emit()

    def cancel(self):
        """Cancela processamento"""
        self._is_cancelled = True


class BatchProcessorWidget(QWidget):
    """Widget para processamento em lote"""

    item_opened = pyqtSignal(object)  # BatchItem concluído, para conferir na aba principal

    def __init__(self, engine, diarization=None, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.diarization = diarization
        self.items = []
        self.worker = None
        self.threads = ThreadKeeper()
        self.config = AppConfig()

        self._init_ui()

    def _init_ui(self):
        """Inicializa interface"""
        layout = QVBoxLayout(self)

        # Lista de arquivos
        files_group = QGroupBox("📁 Arquivos na Fila")
        files_layout = QVBoxLayout(files_group)

        self.file_list = DropListWidget(self.config.supported_formats)
        self.file_list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.file_list.files_dropped.connect(self._on_files_dropped)
        self.file_list.itemDoubleClicked.connect(self._open_item)
        files_layout.addWidget(self.file_list)

        drop_hint = QLabel(f"💡 Arraste arquivos ou pastas para cá. {get_i18n().t('batch_open_tip')}.")
        drop_hint.setWordWrap(True)
        drop_hint.setStyleSheet("color: #888; font-style: italic; padding: 2px;")
        files_layout.addWidget(drop_hint)

        # Botões de arquivo
        file_buttons = QHBoxLayout()

        self.add_files_btn = QPushButton("➕ Adicionar Arquivos")
        self.add_folder_btn = QPushButton("📂 Adicionar Pasta")
        self.remove_btn = QPushButton("🗑️ Remover Selecionados")
        self.clear_btn = QPushButton("🧹 Limpar Lista")

        file_buttons.addWidget(self.add_files_btn)
        file_buttons.addWidget(self.add_folder_btn)
        file_buttons.addWidget(self.remove_btn)
        file_buttons.addWidget(self.clear_btn)

        files_layout.addLayout(file_buttons)
        layout.addWidget(files_group)

        # Configurações
        config_group = QGroupBox("⚙️ Configurações do Lote")
        config_layout = QHBoxLayout(config_group)

        config_layout.addWidget(QLabel("Modelo:"))
        self.model_combo = QComboBox()
        self.model_combo.addItems(WHISPER_MODELS)
        self.model_combo.setCurrentText("large-v3")
        config_layout.addWidget(self.model_combo)

        config_layout.addWidget(QLabel("Idioma:"))
        self.language_combo = QComboBox()
        self.language_combo.addItems(LANGUAGES)
        config_layout.addWidget(self.language_combo)

        self.diarization_check = QCheckBox("Diarização")
        self.diarization_check.setEnabled(bool(self.diarization and self.diarization.available))
        config_layout.addWidget(self.diarization_check)

        self.timestamps_check = QCheckBox(get_i18n().t("export_times"))
        self.timestamps_check.setChecked(True)
        config_layout.addWidget(self.timestamps_check)

        config_layout.addStretch()
        layout.addWidget(config_group)

        # Progresso geral
        progress_group = QGroupBox("📊 Progresso")
        progress_layout = QVBoxLayout(progress_group)

        self.overall_progress = QProgressBar()
        self.overall_progress.setFormat("Total: %v/%m arquivos")
        progress_layout.addWidget(self.overall_progress)

        self.current_progress = QProgressBar()
        self.current_progress.setFormat("Arquivo atual: %p%")
        progress_layout.addWidget(self.current_progress)

        self.status_label = QLabel("Pronto para processar")
        progress_layout.addWidget(self.status_label)

        layout.addWidget(progress_group)

        # Botões de ação
        action_layout = QHBoxLayout()

        self.start_btn = QPushButton("▶️ Iniciar Processamento")
        self.start_btn.setStyleSheet("background-color: #28a745; color: white; padding: 10px;")

        self.cancel_btn = QPushButton("⏹️ Cancelar")
        self.cancel_btn.setEnabled(False)

        self.export_all_btn = QPushButton("📤 Exportar Todos")
        self.export_all_btn.setEnabled(False)

        action_layout.addWidget(self.start_btn)
        action_layout.addWidget(self.cancel_btn)
        action_layout.addWidget(self.export_all_btn)

        layout.addLayout(action_layout)

        # Conectar sinais
        self._connect_signals()

    def _connect_signals(self):
        """Conecta sinais"""
        self.add_files_btn.clicked.connect(self._add_files)
        self.add_folder_btn.clicked.connect(self._add_folder)
        self.remove_btn.clicked.connect(self._remove_selected)
        self.clear_btn.clicked.connect(self._clear_list)
        self.start_btn.clicked.connect(self._start_processing)
        self.cancel_btn.clicked.connect(self._cancel_processing)
        self.export_all_btn.clicked.connect(self._export_all)

    def _on_files_dropped(self, file_paths: list):
        """Callback quando arquivos são arrastados para a lista"""
        for file_path in file_paths:
            self._add_item(file_path)
        self.status_label.setText(f"{len(file_paths)} arquivo(s) adicionado(s) via drag & drop")

    def _add_files(self):
        """Adiciona arquivos à fila"""
        extensions = " ".join([f"*{ext}" for ext in self.config.supported_formats])
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Selecionar Arquivos",
            "",
            f"Arquivos de Mídia ({extensions})"
        )

        for file_path in files:
            self._add_item(file_path)

    def _add_folder(self):
        """Adiciona todos os arquivos de uma pasta"""
        folder = QFileDialog.getExistingDirectory(self, "Selecionar Pasta")

        if folder:
            folder_path = Path(folder)
            for ext in self.config.supported_formats:
                for file_path in folder_path.glob(f"*{ext}"):
                    self._add_item(str(file_path))

    def _add_item(self, file_path: str):
        """Adiciona um item à lista"""
        # Evitar duplicatas: arrastado, o mesmo arquivo vem com / em vez de \
        file_path = str(Path(file_path))
        for item in self.items:
            if item.file_path == file_path:
                return

        item = BatchItem(file_path)
        self.items.append(item)

        list_item = QListWidgetItem(f"⏳ {item.filename}")
        list_item.setData(Qt.ItemDataRole.UserRole, len(self.items) - 1)
        self.file_list.addItem(list_item)

        self._update_progress()

    def _remove_selected(self):
        """Remove itens selecionados"""
        selected = {item.data(Qt.ItemDataRole.UserRole) for item in self.file_list.selectedItems()}
        self.items = [item for i, item in enumerate(self.items) if i not in selected]
        self._refresh_list()
        self._update_progress()

    def _open_item(self, list_item):
        """Envia um resultado para conferência na aba principal"""
        item = self.items[list_item.data(Qt.ItemDataRole.UserRole)]
        if item.result:
            self.item_opened.emit(item)

    def _clear_list(self):
        """Limpa toda a lista"""
        self.items.clear()
        self.file_list.clear()
        self._update_progress()

    def _refresh_list(self):
        """Atualiza lista visual"""
        self.file_list.clear()
        for i, item in enumerate(self.items):
            status_icon = {
                "pending": "⏳",
                "processing": "🔄",
                "completed": "✅",
                "error": "❌"
            }.get(item.status, "⏳")

            list_item = QListWidgetItem(f"{status_icon} {item.filename}")
            list_item.setData(Qt.ItemDataRole.UserRole, i)
            self.file_list.addItem(list_item)

    def _update_progress(self):
        """Atualiza barra de progresso geral"""
        total = len(self.items)
        completed = sum(1 for i in self.items if i.status in ["completed", "error"])

        self.overall_progress.setMaximum(max(1, total))
        self.overall_progress.setValue(completed)

    def _start_processing(self):
        """Inicia processamento em lote"""
        if not self.items:
            QMessageBox.warning(self, "Aviso", "Adicione arquivos à fila primeiro!")
            return

        # Filtrar apenas pendentes
        pending_items = [i for i in self.items if i.status == "pending"]

        if not pending_items:
            QMessageBox.warning(self, "Aviso", "Todos os arquivos já foram processados!")
            return

        self.worker = BatchWorker(
            pending_items,
            self.engine,
            TranscriptionOptions(
                model=self.model_combo.currentText(),
                language=self.language_combo.currentText(),
                diarize=self.diarization_check.isChecked(),
            ),
            self.diarization,
        )

        self.worker.item_started.connect(self._on_item_started)
        self.worker.item_progress.connect(self._on_item_progress)
        self.worker.item_completed.connect(self._on_item_completed)
        self.worker.item_error.connect(self._on_item_error)
        self.worker.batch_completed.connect(self._on_batch_completed)

        self._set_running(True)
        self.status_label.setText("Processando...")
        self.threads.start(self.worker)

    def _set_running(self, running: bool):
        """A lista não muda durante o processamento"""
        self.cancel_btn.setEnabled(running)
        for button in (self.start_btn, self.remove_btn, self.clear_btn):
            button.setEnabled(not running)

    def _cancel_processing(self):
        """Cancela processamento"""
        if self.worker:
            self.worker.cancel()
            self.cancel_btn.setEnabled(False)
            self.status_label.setText("Cancelando...")

    def _on_item_started(self, item: BatchItem):
        """Callback quando item inicia"""
        item.status = "processing"
        self.current_progress.setValue(0)
        self._refresh_list()
        self.status_label.setText(f"Processando: {item.filename}")

    def _on_item_progress(self, item: BatchItem, progress: int):
        """Callback de progresso do item"""
        item.progress = progress
        self.current_progress.setValue(progress)

    def _on_item_completed(self, item: BatchItem, result: dict):
        """Callback quando item completa"""
        item.status = "completed"
        item.result = result
        item.progress = 100
        self._refresh_list()
        self._update_progress()
        logger.info(f"Batch: {item.filename} concluído")

    def _on_item_error(self, item: BatchItem, error: str):
        """Callback quando item falha"""
        item.status = "error"
        item.error = error
        self._refresh_list()
        self._update_progress()
        logger.error(f"Batch: {item.filename} erro: {error}")

    def _on_batch_completed(self):
        """Callback quando lote completa ou é cancelado"""
        for item in self.items:
            if item.status == "processing":  # interrompido: pode ser processado de novo
                item.status = "pending"
        self._refresh_list()
        self._set_running(False)

        completed_items = [i for i in self.items if i.status == "completed" and i.result]
        error_items = [i for i in self.items if i.status == "error"]
        no_speakers = [i for i in completed_items if i.result.get('diarization_error')]
        pending = sum(1 for i in self.items if i.status == "pending")
        self.export_all_btn.setEnabled(bool(completed_items))

        lines = [f"✅ Sucesso: {len(completed_items)}", f"❌ Erros: {len(error_items)}"]
        if pending:
            lines.append(f"⏳ Não processados: {pending}")
        if completed_items:
            lines += ["", self._auto_save_consolidated(completed_items)]
        if error_items:
            lines += ["", "Arquivos com erro:"]
            lines += [f"  • {i.filename}: {i.error}" for i in error_items]
        if no_speakers:
            lines += ["", get_i18n().t("diarization_failed")]
            lines += [f"  • {i.filename}: {i.result['diarization_error']}" for i in no_speakers]

        title = "Processamento Cancelado" if pending else "Processamento Concluído"
        self.status_label.setText(f"{title}: ✅ {len(completed_items)} sucesso, ❌ {len(error_items)} erros")
        QMessageBox.information(self, title, "\n".join(lines))

    def _auto_save_consolidated(self, completed_items: list) -> str:
        """Salva tudo em um único arquivo, na pasta do primeiro áudio. Retorna o aviso."""
        from datetime import datetime
        folder = Path(completed_items[0].file_path).parent
        output_file = folder / f"transcricoes_lote_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
        try:
            output_file.write_text(self._build_consolidated_content(completed_items), encoding='utf-8')
        except OSError as e:
            logger.error(f"Erro ao auto-salvar transcrições: {e}")
            return f"⚠️ Não foi possível salvar em {folder}: {e}\nUse 'Exportar Todos'."
        logger.info(f"Batch: Transcrições consolidadas salvas em {output_file}")
        return f"Transcrições salvas em:\n{output_file}"

    def _build_consolidated_content(self, completed_items: list) -> str:
        """
        Monta o conteúdo consolidado de todas as transcrições.
        
        Formato:
        Caminho: <caminho_do_arquivo>
        
        <texto da transcrição>
        
        ============================================================
        """
        parts = []
        separator = "=" * 60

        for item in completed_items:
            segments = item.result.get('segments')
            if segments and self.timestamps_check.isChecked():
                text = render(segments)
            else:
                text = item.result.get('text', '').strip()
            path = item.file_path

            parts.append(f"Caminho: {path}")
            parts.append("")
            parts.append(text)
            parts.append("")
            parts.append(separator)
            parts.append("")

        return "\n".join(parts)

    def _export_all(self):
        """Exporta resultados em múltiplos formatos"""
        completed_items = [i for i in self.items if i.status == "completed" and i.result]

        if not completed_items:
            QMessageBox.warning(self, "Aviso", "Nenhum resultado para exportar!")
            return

        from PyQt6.QtWidgets import QInputDialog
        formats = ["TXT (consolidado)"] + [
            f"{fmt} (individual por arquivo)"
            for fmt in ("TXT", "DOCX", "SRT", "VTT", "HTML", "CSV", "JSON")
        ]
        selected, ok = QInputDialog.getItem(
            self, "Formato de Exportação", "Selecione o formato:", formats, 0, False
        )

        if not ok:
            return

        if "consolidado" in selected:
            self._export_consolidated_txt(completed_items)
        else:
            self._export_individual(completed_items, selected.split()[0].lower())

    def _export_consolidated_txt(self, completed_items: list):
        """Exporta todas as transcrições em um único TXT"""
        from datetime import datetime
        default_name = f"transcricoes_lote_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"

        filename, _ = QFileDialog.getSaveFileName(
            self, "Salvar Transcrições Consolidadas", default_name,
            "Arquivo de Texto (*.txt);;Todos os arquivos (*.*)"
        )

        if filename:
            content = self._build_consolidated_content(completed_items)
            Path(filename).write_text(content, encoding='utf-8')
            QMessageBox.information(self, "Exportação Concluída",
                f"{len(completed_items)} transcrições salvas em:\n{filename}")
            logger.info(f"Batch TXT: {len(completed_items)} exportadas para {filename}")

    def _export_individual(self, completed_items: list, fmt: str):
        """Exporta cada transcrição como arquivo individual no formato escolhido"""
        output_dir = QFileDialog.getExistingDirectory(self, "Selecionar Pasta de Destino")
        if not output_dir:
            return

        manager = get_export_manager()
        errors = []
        for item in completed_items:
            # unique_path: dois áudios de mesmo nome não podem apagar o resultado um do outro
            target = unique_path(Path(output_dir) / f"{Path(item.file_path).stem}.{fmt}")
            outcome = manager.export(
                item.result, target, fmt,
                include_timestamps=self.timestamps_check.isChecked(),
                include_metadata=True,
                mark_doubts=True,
                delimiter=csv_delimiter(),
            )
            if not outcome.success:
                errors.append(f"  • {item.filename}: {outcome.error}")

        count = len(completed_items) - len(errors)
        message = f"{count} arquivos .{fmt} exportados para:\n{output_dir}"
        if errors:
            QMessageBox.warning(self, "Exportação Concluída", message + "\n\nCom erro:\n" + "\n".join(errors))
        else:
            QMessageBox.information(self, "Exportação Concluída", message)
        logger.info(f"Batch {fmt.upper()}: {count} arquivos exportados para {output_dir}")
