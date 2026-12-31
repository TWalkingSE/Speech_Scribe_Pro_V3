#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
⏱️ Transcrição com temporização - Speech Scribe Pro V3
Tabela sincronizada com o player, editável por frase, e texto corrido.
"""

from typing import Any, Dict, List, Optional

from PyQt6.QtCore import QAbstractTableModel, QEvent, QModelIndex, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QTextCursor
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QStyledItemDelegate,
    QTableView,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from speech_scribe.core.i18n import get_i18n
from speech_scribe.core.timed_text import (
    DEFAULT_INTERVAL,
    FLAG_LOW_CONFIDENCE,
    FLAG_POSSIBLE_HALLUCINATION,
    INAUDIBLE,
    MODE_INTERVAL,
    MODE_PARAGRAPH,
    MODE_PLAIN,
    MODE_SENTENCE,
    MODE_WORD,
    UNKNOWN_SPEAKER,
    build_blocks,
    is_edited,
    low_confidence_words,
    plain_text,
    rename_speaker,
    render,
    set_segment_text,
    time_labels,
    visible_segments,
)

COL_TIME, COL_SPEAKER, COL_TEXT, COL_REVIEWED = range(4)

_CURRENT = QColor(0, 120, 212, 90)
_LOW_CONFIDENCE = QColor(255, 193, 7, 70)
_HALLUCINATION = QColor(220, 53, 69, 70)


class TranscriptModel(QAbstractTableModel):
    """Blocos de um modo de apresentação. Só o modo por frase é editável."""

    edited = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.segments: List[dict] = []
        self.blocks: List[dict] = []
        self._labels: List[str] = []
        self.mode = MODE_SENTENCE
        self.live = False
        self.current_row = -1
        self._has_speakers = False

    def load(self, segments: List[dict], mode: str, interval: float, live: bool = False):
        self.beginResetModel()
        self.segments, self.mode, self.live = segments, mode, live
        self.current_row = -1
        if mode == MODE_SENTENCE:
            # Inclui frases apagadas, para que possam ser restauradas
            self.blocks = [self._sentence_block(i, s) for i, s in enumerate(segments)]
        else:
            self.blocks = build_blocks(segments, mode, interval)
        self._labels = time_labels(self.blocks, mode)
        self._has_speakers = any(s.get('speaker') for s in segments)
        self.endResetModel()

    @staticmethod
    def _sentence_block(index: int, segment: dict) -> dict:
        return {'start': segment['start'], 'end': segment['end'], 'text': segment.get('text', ''),
                'speaker': segment.get('speaker', ''), 'segments': [index]}

    def append(self, segment: dict):
        row = len(self.blocks)
        self.beginInsertRows(QModelIndex(), row, row)
        self.segments.append(segment)
        self.blocks.append(self._sentence_block(row, segment))
        self._labels += time_labels(self.blocks[-1:], self.mode)
        self.endInsertRows()

    @property
    def editable(self) -> bool:
        return self.mode == MODE_SENTENCE and not self.live

    def segment_at(self, row: int) -> dict:
        return self.segments[self.blocks[row]['segments'][0]]

    def row_at_time(self, seconds: float) -> int:
        """Última linha que já começou, se a fala (ou a pausa seguinte) ainda está nela"""
        low, high = 0, len(self.blocks)
        while low < high:
            middle = (low + high) // 2
            if self.blocks[middle]['start'] <= seconds:
                low = middle + 1
            else:
                high = middle
        row = low - 1
        if row < 0 or seconds > self.blocks[row]['end'] + 0.3:
            return -1
        return row

    def set_current_row(self, row: int):
        if row == self.current_row:
            return
        previous, self.current_row = self.current_row, row
        for changed in (previous, row):
            if 0 <= changed < len(self.blocks):
                self.dataChanged.emit(self.index(changed, 0), self.index(changed, COL_REVIEWED),
                                      [Qt.ItemDataRole.BackgroundRole])

    # --- Interface do Qt ---

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.blocks)

    def columnCount(self, parent=QModelIndex()):
        return 4

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            t = get_i18n().t
            return [t("col_time"), t("col_speaker"), t("col_text"), t("col_reviewed")][section]
        return None

    def flags(self, index):
        flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if self.editable:
            if index.column() in (COL_SPEAKER, COL_TEXT):
                flags |= Qt.ItemFlag.ItemIsEditable
            elif index.column() == COL_REVIEWED:
                flags |= Qt.ItemFlag.ItemIsUserCheckable
        return flags

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row, column = index.row(), index.column()
        block = self.blocks[row]

        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.EditRole):
            if column == COL_TIME:
                return self._labels[row]
            if column == COL_SPEAKER:
                if role == Qt.ItemDataRole.DisplayRole and self._has_speakers and self.mode != MODE_INTERVAL:
                    return block['speaker'] or UNKNOWN_SPEAKER
                return block['speaker']
            if column == COL_TEXT:
                if role == Qt.ItemDataRole.DisplayRole and not block['text']:
                    return get_i18n().t("sentence_removed")
                return block['text']
            return None

        if role == Qt.ItemDataRole.BackgroundRole and row == self.current_row:
            return _CURRENT
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft

        if self.mode != MODE_SENTENCE:
            return None
        segment = self.segment_at(row)

        if role == Qt.ItemDataRole.CheckStateRole and column == COL_REVIEWED:
            return Qt.CheckState.Checked if segment.get('reviewed') else Qt.CheckState.Unchecked
        if role == Qt.ItemDataRole.BackgroundRole and column == COL_TEXT:
            if not segment.get('reviewed') and not is_edited(segment):
                flags = segment.get('flags', [])
                if FLAG_POSSIBLE_HALLUCINATION in flags:
                    return _HALLUCINATION
                if FLAG_LOW_CONFIDENCE in flags:
                    return _LOW_CONFIDENCE
        if role == Qt.ItemDataRole.FontRole and column == COL_TEXT and is_edited(segment):
            font = QFont()
            font.setItalic(True)
            return font
        if role == Qt.ItemDataRole.ToolTipRole and column == COL_TEXT:
            return self._tooltip(segment)
        return None

    @staticmethod
    def _tooltip(segment: dict) -> Optional[str]:
        t = get_i18n().t
        lines = []
        if is_edited(segment):
            lines.append(f"{t('tip_original')} {segment['original_text']}")
        else:
            if FLAG_POSSIBLE_HALLUCINATION in segment.get('flags', []):
                lines.append(t("tip_hallucination"))
            if 'confidence' in segment:
                lines.append(f"{t('tip_confidence')} {segment['confidence']:.0%}")
            doubtful = low_confidence_words(segment)
            if doubtful:
                lines.append(f"{t('tip_doubtful_words')} {', '.join(doubtful)}")
        if segment.get('source_text'):
            lines.append(f"{t('tip_source')} {segment['source_text']}")
        return '\n'.join(lines) or None

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):
        if not index.isValid() or not self.editable:
            return False
        row, column = index.row(), index.column()
        segment = self.segment_at(row)

        if role == Qt.ItemDataRole.CheckStateRole and column == COL_REVIEWED:
            segment['reviewed'] = Qt.CheckState(value) == Qt.CheckState.Checked
        elif role == Qt.ItemDataRole.EditRole and column == COL_TEXT:
            if not set_segment_text(segment, str(value)):
                return False
        elif role == Qt.ItemDataRole.EditRole and column == COL_SPEAKER:
            speaker = str(value).strip()
            if speaker == segment.get('speaker', ''):
                return False
            segment['speaker'] = speaker
            for word in segment.get('words') or []:
                word['speaker'] = speaker
            self._has_speakers = any(s.get('speaker') for s in self.segments)
        else:
            return False

        self.blocks[row] = self._sentence_block(self.blocks[row]['segments'][0], segment)
        self.dataChanged.emit(self.index(row, 0), self.index(row, COL_REVIEWED))
        self.edited.emit()
        return True


class _TextDelegate(QStyledItemDelegate):
    """Editor de várias linhas. Enter confirma, Esc cancela, Ctrl+I insere [inaudível]."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.editor: Optional[QPlainTextEdit] = None

    def createEditor(self, parent, option, index):
        if index.column() != COL_TEXT:
            return super().createEditor(parent, option, index)
        editor = QPlainTextEdit(parent)
        editor.setMinimumHeight(70)
        self.editor = editor
        editor.destroyed.connect(self._forget_editor)
        return editor

    def _forget_editor(self):
        self.editor = None

    def setEditorData(self, editor, index):
        if isinstance(editor, QPlainTextEdit):
            editor.setPlainText(index.data(Qt.ItemDataRole.EditRole) or '')
            editor.moveCursor(QTextCursor.MoveOperation.End)
        else:
            super().setEditorData(editor, index)

    def setModelData(self, editor, model, index):
        if isinstance(editor, QPlainTextEdit):
            model.setData(index, editor.toPlainText())
        else:
            super().setModelData(editor, model, index)

    def eventFilter(self, editor, event):
        if isinstance(editor, QPlainTextEdit) and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.commitData.emit(editor)
                self.closeEditor.emit(editor)
                return True
            if event.key() == Qt.Key.Key_I and event.modifiers() == Qt.KeyboardModifier.ControlModifier:
                editor.insertPlainText(INAUDIBLE)
                return True
        return super().eventFilter(editor, event)


class TimedTranscriptWidget(QWidget):
    """Área de resultado: mostra, sincroniza e edita a transcrição"""

    seek_requested = pyqtSignal(float)  # Instante clicado, em segundos
    edited = pyqtSignal()               # A transcrição mudou
    mode_changed = pyqtSignal(str)

    _MODES = (
        (MODE_SENTENCE, "mode_sentence"),
        (MODE_PARAGRAPH, "mode_paragraph"),
        (MODE_INTERVAL, "mode_interval"),
        (MODE_WORD, "mode_word"),
        (MODE_PLAIN, "mode_plain"),
    )

    def __init__(self, parent=None):
        super().__init__(parent)
        self.result: Optional[Dict[str, Any]] = None
        self._live = False
        self._build_ui()

        # Recalcula alturas uma vez após mudanças em sequência (ex.: redimensionar)
        self._resize_timer = QTimer(self)
        self._resize_timer.setSingleShot(True)
        self._resize_timer.setInterval(120)
        self._resize_timer.timeout.connect(self._fit_rows)

    def _build_ui(self):
        t = get_i18n().t
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        bar = QHBoxLayout()
        bar.addWidget(QLabel(t("view_mode")))
        self.mode_combo = QComboBox()
        for mode, key in self._MODES:
            self.mode_combo.addItem(t(key), mode)
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        bar.addWidget(self.mode_combo)

        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(5, 600)
        self.interval_spin.setSingleStep(5)
        self.interval_spin.setValue(DEFAULT_INTERVAL)
        self.interval_spin.setSuffix(" s")
        self.interval_spin.valueChanged.connect(self._refresh)
        self.interval_spin.hide()
        bar.addWidget(self.interval_spin)

        self.follow_check = QCheckBox(t("follow_audio"))
        self.follow_check.setChecked(True)
        self.follow_check.setToolTip(t("follow_audio_tip"))
        bar.addWidget(self.follow_check)

        self.inaudible_btn = QPushButton(INAUDIBLE)
        self.inaudible_btn.setToolTip(t("inaudible_tip"))
        self.inaudible_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # não fecha o editor aberto
        self.inaudible_btn.clicked.connect(self._mark_inaudible)
        bar.addWidget(self.inaudible_btn)

        self.speaker_btn = QPushButton(t("rename_speaker"))
        self.speaker_btn.setToolTip(t("rename_speaker_tip"))
        self.speaker_btn.clicked.connect(self._rename_speaker)
        bar.addWidget(self.speaker_btn)

        bar.addStretch()
        self.summary_label = QLabel()
        bar.addWidget(self.summary_label)
        layout.addLayout(bar)

        self.model = TranscriptModel(self)
        self.model.edited.connect(self._on_edited)

        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed
        )
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setWordWrap(True)
        self.table.setMinimumHeight(220)
        self.table.verticalHeader().hide()
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_menu)
        self.table.clicked.connect(self._on_clicked)
        self._delegate = _TextDelegate(self.table)
        self.table.setItemDelegate(self._delegate)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(COL_TIME, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(COL_SPEAKER, QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(COL_TEXT, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(COL_REVIEWED, QHeaderView.ResizeMode.ResizeToContents)
        header.resizeSection(COL_SPEAKER, 130)

        self.text_edit = QTextEdit()
        self.text_edit.setPlaceholderText(t("result_placeholder"))
        self.text_edit.textChanged.connect(self._on_plain_edited)

        self.stack = QStackedWidget()
        self.stack.addWidget(self.table)
        self.stack.addWidget(self.text_edit)
        layout.addWidget(self.stack)
        self._refresh()

    # ================================
    # Conteúdo
    # ================================

    def mode(self) -> str:
        return self.mode_combo.currentData()

    def set_mode(self, mode: str):
        index = self.mode_combo.findData(mode)
        if index >= 0:
            self.mode_combo.setCurrentIndex(index)

    def interval(self) -> int:
        return self.interval_spin.value()

    def set_result(self, result: Dict[str, Any]):
        """Mostra um resultado. As edições alteram este mesmo dicionário."""
        self._live = False
        self.result = result
        self._refresh()

    def clear(self):
        self._live = False
        self.result = None
        self._refresh()

    def begin_live(self):
        """Prepara a tabela para receber trechos durante a transcrição"""
        self.result = None
        self._live = True
        self._refresh()

    def append_live(self, segment: dict):
        if not self._live or not segment.get('text'):
            return
        if self.model.blocks and segment['start'] < self.model.blocks[-1]['start']:
            self.model.load([], MODE_SENTENCE, 0, live=True)  # recomeçou (ex.: GPU falhou)
        self.model.append(segment)
        self.table.resizeRowToContents(self.model.rowCount() - 1)
        self.table.scrollToBottom()

    def text(self) -> str:
        """O que está na tela, no modo escolhido"""
        if self._has_segments():
            return render(self.result['segments'], self.mode(), self.interval())
        return self.text_edit.toPlainText()

    def _has_segments(self) -> bool:
        return bool(self.result and self.result.get('segments'))

    def _refresh(self, *_):
        timed = self._has_segments()
        mode = self.mode()
        show_table = self._live or (timed and mode != MODE_PLAIN)
        self.stack.setCurrentWidget(self.table if show_table else self.text_edit)

        if self._live:
            self.model.load([], MODE_SENTENCE, 0, live=True)
        elif timed and mode != MODE_PLAIN:
            self.model.load(self.result['segments'], mode, self.interval())
        else:
            self.model.load([], MODE_SENTENCE, 0)
            text = plain_text(self.result['segments']) if timed else (self.result or {}).get('text', '')
            self.text_edit.blockSignals(True)
            self.text_edit.setPlainText(text)
            self.text_edit.blockSignals(False)

        self.text_edit.setReadOnly(timed)
        self.mode_combo.setEnabled(timed or not self._live)
        self.interval_spin.setVisible(mode == MODE_INTERVAL)
        self.table.setColumnHidden(COL_REVIEWED, self._live or mode != MODE_SENTENCE)
        self.table.setColumnHidden(COL_SPEAKER, self._live or mode in (MODE_INTERVAL, MODE_WORD))
        self.inaudible_btn.setEnabled(self.model.editable and timed)
        self.speaker_btn.setEnabled(timed)
        self._fit_rows()
        self._update_summary()

    def _fit_rows(self):
        if self.model.mode == MODE_WORD:
            return  # uma palavra por linha: altura padrão, e podem ser milhares
        self.table.resizeRowsToContents()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._resize_timer.start()

    def _update_summary(self):
        if not self._has_segments():
            self.summary_label.clear()
            return
        t = get_i18n().t
        segments = visible_segments(self.result['segments'])
        doubtful = sum(
            1 for s in segments if s.get('flags') and not s.get('reviewed') and not is_edited(s)
        )
        reviewed = sum(bool(s.get('reviewed')) for s in segments)
        self.summary_label.setText(
            t("summary").format(total=len(segments), doubtful=doubtful, reviewed=reviewed)
        )

    def _on_mode_changed(self, *_):
        self._refresh()
        self.mode_changed.emit(self.mode())

    # ================================
    # Sincronização com o player
    # ================================

    def highlight_time(self, seconds: float):
        """Destaca a linha que está sendo ouvida"""
        if self.stack.currentWidget() is not self.table or self._live:
            return
        row = self.model.row_at_time(seconds)
        if row == self.model.current_row:
            return
        self.model.set_current_row(row)
        editing = self.table.state() == QAbstractItemView.State.EditingState
        if row >= 0 and self.follow_check.isChecked() and not editing:
            self.table.scrollTo(self.model.index(row, COL_TEXT))

    def _on_clicked(self, index):
        if index.column() != COL_REVIEWED and not self._live:
            self.seek_requested.emit(self.model.blocks[index.row()]['start'])

    # ================================
    # Edição
    # ================================

    def commit_editor(self):
        """Confirma o texto do editor aberto, para não perdê-lo ao trocar de conteúdo"""
        if self._delegate.editor is not None:
            self._delegate.commitData.emit(self._delegate.editor)
            self._delegate.closeEditor.emit(self._delegate.editor)

    def _on_edited(self):
        self.result['text'] = plain_text(self.result['segments'])
        self._update_summary()
        self._resize_timer.start()
        self.edited.emit()

    def _on_plain_edited(self):
        """Resultado sem tempos (histórico antigo): a edição é no texto corrido"""
        if self.result is None or self._has_segments():
            return
        self.result.setdefault('original_text', self.result.get('text', ''))
        self.result['text'] = self.text_edit.toPlainText()
        self.edited.emit()

    def _selected_rows(self) -> List[int]:
        return sorted({index.row() for index in self.table.selectionModel().selectedRows()})

    def _mark_inaudible(self):
        """No editor aberto, insere no cursor. Senão, marca as frases selecionadas."""
        if self._delegate.editor is not None:
            self._delegate.editor.insertPlainText(INAUDIBLE)
            return
        for row in self._selected_rows():
            self.model.setData(self.model.index(row, COL_TEXT), INAUDIBLE)

    def _rename_speaker(self):
        if not self._has_segments():
            return
        t = get_i18n().t
        names = list(dict.fromkeys(s.get('speaker', '') for s in self.result['segments']))
        labels = [name or UNKNOWN_SPEAKER for name in names]
        label, ok = QInputDialog.getItem(self, t("rename_speaker"), t("rename_which"), labels, 0, False)
        if not ok:
            return
        old = names[labels.index(label)]
        new, ok = QInputDialog.getText(self, t("rename_speaker"), t("rename_to").format(name=label), text=old)
        if ok and new.strip() and new.strip() != old:
            rename_speaker(self.result, old, new.strip())
            self._refresh()
            self.edited.emit()

    def _show_menu(self, position):
        rows = self._selected_rows()
        if not rows or not self.model.editable or not self._has_segments():
            return
        t = get_i18n().t
        menu = QMenu(self)
        restore = menu.addAction(t("menu_restore"))
        restore.setEnabled(any(is_edited(self.model.segment_at(r)) for r in rows))
        reviewed = menu.addAction(t("menu_reviewed"))
        inaudible = menu.addAction(t("menu_inaudible"))
        remove = menu.addAction(t("menu_remove"))

        chosen = menu.exec(self.table.viewport().mapToGlobal(position))
        for row in rows:
            index = self.model.index(row, COL_TEXT)
            if chosen is restore and is_edited(self.model.segment_at(row)):
                self.model.setData(index, self.model.segment_at(row)['original_text'])
            elif chosen is reviewed:
                self.model.setData(self.model.index(row, COL_REVIEWED), Qt.CheckState.Checked,
                                   Qt.ItemDataRole.CheckStateRole)
            elif chosen is inaudible:
                self.model.setData(index, INAUDIBLE)
            elif chosen is remove:
                self.model.setData(index, '')

    # ================================
    # Busca
    # ================================

    def find(self, query: str) -> List[int]:
        """Posições encontradas: linhas da tabela ou caracteres do texto corrido"""
        query = query.lower()
        if not query:
            return []
        if self.stack.currentWidget() is self.table:
            return [i for i, b in enumerate(self.model.blocks) if query in b['text'].lower()]

        text, matches, start = self.text_edit.toPlainText().lower(), [], 0
        while (position := text.find(query, start)) != -1:
            matches.append(position)
            start = position + 1
        return matches

    def go_to_match(self, match: int, length: int):
        if self.stack.currentWidget() is self.table:
            if match < self.model.rowCount():
                self.table.selectRow(match)
                self.table.scrollTo(self.model.index(match, COL_TEXT),
                                    QAbstractItemView.ScrollHint.PositionAtCenter)
            return
        cursor = self.text_edit.textCursor()
        cursor.setPosition(match)
        cursor.setPosition(match + length, QTextCursor.MoveMode.KeepAnchor)
        self.text_edit.setTextCursor(cursor)
        self.text_edit.ensureCursorVisible()


__all__ = ['TimedTranscriptWidget', 'TranscriptModel']
