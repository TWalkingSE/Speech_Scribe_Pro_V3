#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
🔧 Melhorias de Interface - Speech Scribe Pro V3
Widgets e funcionalidades adicionais para a GUI
"""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)


class HistoryDialog(QDialog):
    """Diálogo para visualizar histórico de transcrições"""

    record_selected = pyqtSignal(object)  # Emitido quando um registro é selecionado

    def __init__(self, history, parent=None):
        super().__init__(parent)
        self.history = history
        self.setWindowTitle("📜 Histórico de Transcrições")
        self.setMinimumSize(600, 400)
        self.setup_ui()
        self.load_history()

    def setup_ui(self):
        layout = QVBoxLayout(self)

        # Busca
        search_layout = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Buscar no histórico...")
        self.search_input.textChanged.connect(self.on_search)
        search_layout.addWidget(self.search_input)
        layout.addLayout(search_layout)

        # Lista de transcrições
        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self.on_item_selected)
        layout.addWidget(self.list_widget)

        # Preview
        self.preview = QTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setMaximumHeight(100)
        layout.addWidget(self.preview)

        # Estatísticas
        self.stats_label = QLabel()
        layout.addWidget(self.stats_label)

        # Botões
        btn_layout = QHBoxLayout()

        self.load_btn = QPushButton("📂 Carregar")
        self.load_btn.clicked.connect(self.load_selected)
        btn_layout.addWidget(self.load_btn)

        self.delete_btn = QPushButton("🗑️ Excluir")
        self.delete_btn.clicked.connect(self.delete_selected)
        btn_layout.addWidget(self.delete_btn)

        self.clear_btn = QPushButton("🧹 Limpar Tudo")
        self.clear_btn.clicked.connect(self.clear_history)
        btn_layout.addWidget(self.clear_btn)

        self.export_btn = QPushButton("📤 Exportar Histórico")
        self.export_btn.clicked.connect(self.export_history)
        btn_layout.addWidget(self.export_btn)

        btn_layout.addStretch()

        self.close_btn = QPushButton("Fechar")
        self.close_btn.clicked.connect(self.close)
        btn_layout.addWidget(self.close_btn)

        layout.addLayout(btn_layout)

        # Conectar seleção
        self.list_widget.currentRowChanged.connect(self.on_selection_changed)

        # Estilo
        self.setStyleSheet("""
            QDialog { background: #1e1e1e; color: white; }
            QLineEdit, QTextEdit, QListWidget { 
                background: #2d2d2d; color: white; border: 1px solid #555; 
            }
            QPushButton { 
                padding: 8px 15px; background: #3d3d3d; color: white; 
                border: 1px solid #555; border-radius: 3px;
            }
            QPushButton:hover { background: #4d4d4d; }
        """)

    def load_history(self):
        """Carrega histórico na lista"""
        self._fill(self.history.get_recent(500))

        # Estatísticas
        stats = self.history.get_stats()
        self.stats_label.setText(
            f"📊 Total: {stats['total_transcriptions']} transcrições | "
            f"{stats['total_words']:,} palavras | "
            f"{stats['total_duration_minutes']:.1f} min de áudio"
        )

    def on_search(self, query: str):
        """Busca no histórico"""
        self._fill(self.history.search(query, limit=500) if query else self.history.get_recent(500))

    def _fill(self, records):
        """Preenche a lista. ⏱️ indica registros que reabrem com tempos."""
        self.list_widget.clear()
        for record in records:
            icon = "⏱️" if record.has_timing else "📄"
            item = QListWidgetItem(
                f"{icon} {record.file_name} - {record.created_at[:10]} "
                f"({record.language or '?'}, {record.word_count} palavras)"
            )
            item.setData(Qt.ItemDataRole.UserRole, record)
            self.list_widget.addItem(item)

    def on_selection_changed(self, row: int):
        """Atualiza preview quando seleção muda"""
        if row >= 0:
            item = self.list_widget.item(row)
            record = item.data(Qt.ItemDataRole.UserRole)
            self.preview.setText(record.text[:500] + "..." if len(record.text) > 500 else record.text)

    def on_item_selected(self, item):
        """Carrega transcrição selecionada"""
        self.load_selected()

    def load_selected(self):
        """Carrega a transcrição selecionada"""
        item = self.list_widget.currentItem()
        if item:
            record = item.data(Qt.ItemDataRole.UserRole)
            self.record_selected.emit(record)
            self.accept()

    def delete_selected(self):
        """Exclui a transcrição selecionada"""
        item = self.list_widget.currentItem()
        if item:
            record = item.data(Qt.ItemDataRole.UserRole)
            if QMessageBox.question(self, "Confirmar", f"Excluir '{record.file_name}'?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
                self.history.delete(record.id)
                self.load_history()

    def clear_history(self):
        """Limpa todo o histórico"""
        if QMessageBox.question(self, "Confirmar", "Limpar todo o histórico, inclusive as correções feitas nas transcrições?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes:
            self.history.clear()
            self.load_history()

    def export_history(self):
        """Exporta histórico completo para JSON ou CSV"""
        from datetime import datetime
        from pathlib import Path

        from PyQt6.QtWidgets import QFileDialog

        filename, selected_filter = QFileDialog.getSaveFileName(
            self, "Exportar Histórico",
            f"historico_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            "JSON (*.json);;CSV (*.csv)"
        )
        if not filename:
            return

        output = Path(filename)
        if output.suffix == '.csv':
            ok = self.history.export_csv(output)
        else:
            ok = self.history.export_json(output)

        if ok:
            QMessageBox.information(self, "Exportação", f"Histórico exportado para:\n{output}")
        else:
            QMessageBox.warning(self, "Erro", "Falha ao exportar histórico.")


__all__ = [
    'HistoryDialog',
]
