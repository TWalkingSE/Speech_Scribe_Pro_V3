#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
📤 Opções de exportação - Speech Scribe Pro V3
"""

from typing import Any, Dict

from PyQt6.QtWidgets import QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout

from speech_scribe.core.i18n import get_i18n
from speech_scribe.core.timed_text import MODE_INTERVAL, MODE_PARAGRAPH, MODE_SENTENCE

# Formato: (rótulo, opções que fazem sentido nele)
_FORMATS = {
    'docx': ("Word (.docx)", {'times', 'header', 'doubts', 'stats'}),
    'txt': ("Texto (.txt)", {'times', 'header'}),
    'srt': ("Legenda SRT (.srt)", set()),
    'vtt': ("Legenda VTT (.vtt)", set()),
    'html': ("Página HTML (.html)", {'times', 'header', 'doubts'}),
    'csv': ("Planilha CSV (.csv)", set()),
    'json': ("JSON (.json)", set()),
}


def csv_delimiter() -> str:
    """O Excel em português e espanhol separa colunas por ponto e vírgula"""
    return ',' if get_i18n().lang == 'en' else ';'


class ExportDialog(QDialog):
    """Escolhe formato e conteúdo. As escolhas ficam salvas para a próxima vez."""

    def __init__(self, settings, has_times: bool, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.has_times = has_times
        t = get_i18n().t
        self.setWindowTitle(t("export_title"))
        layout = QFormLayout(self)

        self.format_combo = QComboBox()
        for key, (label, _) in _FORMATS.items():
            if has_times or key not in ('srt', 'vtt', 'csv'):
                self.format_combo.addItem(label, key)
        layout.addRow(t("export_format"), self.format_combo)

        self.times_check = self._add_check(layout, t("export_times"), 'times', True)

        self.layout_combo = QComboBox()
        for mode, key in ((MODE_SENTENCE, "mode_sentence"), (MODE_PARAGRAPH, "mode_paragraph"),
                          (MODE_INTERVAL, "mode_interval")):
            self.layout_combo.addItem(t(key), mode)
        layout.addRow(t("export_layout"), self.layout_combo)

        self.header_check = self._add_check(layout, t("export_header"), 'header', True)
        self.doubts_check = self._add_check(layout, t("export_doubts"), 'doubts', True)
        self.stats_check = self._add_check(layout, t("export_stats"), 'stats', False)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(t("export_choose_file"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

        self._select(self.format_combo, settings.get_export_option('format', 'docx'))
        self._select(self.layout_combo, settings.get_export_option('layout', MODE_SENTENCE))
        self.format_combo.currentIndexChanged.connect(self._update_enabled)
        self.times_check.toggled.connect(self._update_enabled)
        self._update_enabled()

    def _add_check(self, layout, text: str, name: str, default: bool) -> QCheckBox:
        check = QCheckBox(text)
        check.setChecked(self.settings.get_export_option(name, default))
        layout.addRow(check)
        return check

    @staticmethod
    def _select(combo: QComboBox, value: str):
        index = combo.findData(value)
        if index >= 0:
            combo.setCurrentIndex(index)

    def _update_enabled(self, *_):
        allowed = _FORMATS[self.format()][1]
        self.times_check.setEnabled(self.has_times and 'times' in allowed)
        self.layout_combo.setEnabled(self.times_check.isEnabled() and self.times_check.isChecked())
        self.header_check.setEnabled('header' in allowed)
        self.doubts_check.setEnabled(self.has_times and 'doubts' in allowed)
        self.stats_check.setEnabled(self.has_times and 'stats' in allowed)

    def format(self) -> str:
        return self.format_combo.currentData()

    def options(self, interval: int) -> Dict[str, Any]:
        """Opções no formato esperado pelos exportadores"""
        return {
            'include_timestamps': self.times_check.isEnabled() and self.times_check.isChecked(),
            'mode': self.layout_combo.currentData(),
            'interval': interval,
            'include_metadata': self.header_check.isChecked(),
            'mark_doubts': self.doubts_check.isEnabled() and self.doubts_check.isChecked(),
            'include_stats': self.stats_check.isEnabled() and self.stats_check.isChecked(),
            'delimiter': csv_delimiter(),
        }

    def accept(self):
        for name, value in (
            ('format', self.format()),
            ('layout', self.layout_combo.currentData()),
            ('times', self.times_check.isChecked()),
            ('header', self.header_check.isChecked()),
            ('doubts', self.doubts_check.isChecked()),
            ('stats', self.stats_check.isChecked()),
        ):
            self.settings.set_export_option(name, value)
        super().accept()


__all__ = ['ExportDialog', 'csv_delimiter']
