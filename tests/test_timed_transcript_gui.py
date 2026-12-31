"""Interface com temporização: tabela, janela principal, fila, lote e microfone."""

import time
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("PyQt6")
pytest.importorskip("pytestqt")

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QDialog, QFileDialog, QInputDialog, QMessageBox

from speech_scribe.core.exceptions import TranscriptionCancelled, TranscriptionProcessError
from speech_scribe.gui.batch_processor import BatchProcessorWidget
from speech_scribe.gui.timed_transcript import COL_REVIEWED, COL_SPEAKER, COL_TEXT, COL_TIME, TimedTranscriptWidget

DISPLAY = Qt.ItemDataRole.DisplayRole


def make_result(path='a.wav', name=''):
    def sentence(start, end, text, **extra):
        tokens = text.split()
        step = (end - start) / len(tokens)
        words = [{'start': start + i * step, 'end': start + (i + 1) * step, 'word': f' {t}', 'probability': 0.9}
                 for i, t in enumerate(tokens)]
        return {'start': start, 'end': end, 'text': text, 'words': words, 'confidence': 0.9, **extra}

    segments = [
        sentence(0.0, 2.0, f'Bom dia {name}.'.replace(' .', '.')),
        sentence(3.0049, 7.0, 'O contrato foi assinado.', flags=['baixa_confianca']),
        sentence(8.0, 9.0, 'Obrigado.'),
    ]
    return {'text': ' '.join(s['text'] for s in segments), 'segments': segments, 'language': 'pt',
            'duration': 10.0, 'processing_time': 0.1, 'model_used': 'tiny', 'source': {'file': str(path)}}


class FakeEngine:
    """Substitui o Whisper: responde na hora, falha ou fica esperando o cancelamento"""

    def __init__(self):
        self.calls, self.options = [], []
        self.fail, self.block = set(), set()
        self.hardware = SimpleNamespace(optimizations={})

    def transcribe(self, path, options=None, diarizer=None, on_progress=None, on_status=None,
                   on_segment=lambda s: None, is_cancelled=lambda: False):
        name = Path(path).stem
        self.calls.append(name)
        self.options.append(options)
        if name in self.fail:
            raise TranscriptionProcessError(str(path), 'falhou')
        result = make_result(path, name)
        on_segment(result['segments'][0])
        deadline = time.time() + 5
        while name in self.block and not is_cancelled() and time.time() < deadline:
            time.sleep(0.005)
        if is_cancelled():
            raise TranscriptionCancelled()
        return result


@pytest.fixture
def messages(monkeypatch):
    """Registra os avisos em vez de abrir janelas"""
    shown = []
    for kind in ('information', 'warning', 'critical', 'question'):
        def show(*args, _kind=kind, **_kwargs):
            shown.append((_kind, args[1], args[2]))
            return QMessageBox.StandardButton.Yes
        monkeypatch.setattr(QMessageBox, kind, staticmethod(show))
    return shown


@pytest.fixture
def audio(tmp_path):
    def make(name):
        path = tmp_path / f'{name}.wav'
        with wave.open(str(path), 'wb') as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(16000)
            f.writeframes(b'\0\0' * 160000)
        return str(path)
    return make


class TestWidget:
    @pytest.fixture
    def widget(self, qtbot):
        widget = TimedTranscriptWidget()
        qtbot.addWidget(widget)
        widget.resize(900, 500)
        widget.show()
        widget.set_result(make_result())
        return widget

    @staticmethod
    def cell(widget, row, column, role=DISPLAY):
        return widget.model.data(widget.model.index(row, column), role)

    def edit(self, widget, row, text, column=COL_TEXT):
        return widget.model.setData(widget.model.index(row, column), text)

    def test_shows_sentences_with_times(self, widget):
        assert widget.model.rowCount() == 3
        assert self.cell(widget, 1, COL_TIME) == '00:00:03 - 00:00:07'
        assert self.cell(widget, 1, COL_TEXT) == 'O contrato foi assinado.'
        assert widget.text().splitlines()[1] == '[00:00:03 - 00:00:07] O contrato foi assinado.'

    def test_click_seeks_to_sentence(self, widget, qtbot):
        rect = widget.table.visualRect(widget.model.index(1, COL_TEXT))
        with qtbot.waitSignal(widget.seek_requested) as signal:
            qtbot.mouseClick(widget.table.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
        assert signal.args == [3.0049]

    def test_clicked_time_highlights_the_same_row(self, widget):
        """O player recebe milissegundos inteiros: não pode cair na frase anterior"""
        import math
        widget.highlight_time(math.ceil(3.0049 * 1000) / 1000)
        assert widget.model.current_row == 1
        widget.highlight_time(7.8)
        assert widget.model.current_row == -1  # silêncio

    def test_edit_keeps_original_and_updates_text(self, widget, qtbot):
        with qtbot.waitSignal(widget.edited):
            self.edit(widget, 1, 'O contrato não foi\nassinado.')
        segment = widget.result['segments'][1]
        assert segment['text'] == 'O contrato não foi assinado.'
        assert segment['original_text'] == 'O contrato foi assinado.'
        assert 'não foi assinado' in widget.result['text']
        self.edit(widget, 1, 'O contrato foi assinado.')
        assert 'original_text' not in segment

    def test_editor_confirms_with_enter(self, widget, qtbot):
        widget.table.edit(widget.model.index(2, COL_TEXT))
        editor = widget._delegate.editor
        editor.selectAll()
        qtbot.keyClicks(editor, 'Muito obrigado ')
        qtbot.keyClick(editor, Qt.Key.Key_I, Qt.KeyboardModifier.ControlModifier)
        qtbot.keyClick(editor, Qt.Key.Key_Return)
        assert widget.result['segments'][2]['text'] == 'Muito obrigado [inaudível]'

    def test_open_editor_is_not_lost(self, widget, qtbot):
        widget.table.edit(widget.model.index(2, COL_TEXT))
        widget._delegate.editor.setPlainText('Grato.')
        widget.commit_editor()
        assert widget.result['segments'][2]['text'] == 'Grato.'

    def test_doubt_mark_leaves_after_review(self, widget):
        background = Qt.ItemDataRole.BackgroundRole
        assert self.cell(widget, 1, COL_TEXT, background) is not None
        assert '1 a verificar' in widget.summary_label.text()
        widget.model.setData(widget.model.index(1, COL_REVIEWED), Qt.CheckState.Checked.value,
                             Qt.ItemDataRole.CheckStateRole)
        assert self.cell(widget, 1, COL_TEXT, background) is None
        assert '0 a verificar, 1 conferidas' in widget.summary_label.text()

    def test_removed_sentence_can_be_restored(self, widget):
        self.edit(widget, 0, '')
        assert widget.model.rowCount() == 3
        assert 'Bom dia' not in widget.text()
        self.edit(widget, 0, widget.result['segments'][0]['original_text'])
        assert 'Bom dia' in widget.text()

    @pytest.mark.parametrize('mode,rows', [('paragrafo', 1), ('intervalo', 2), ('palavra', 7)])
    def test_other_modes_are_read_only(self, widget, mode, rows):
        widget.interval_spin.setValue(5)
        widget.set_mode(mode)
        assert widget.model.rowCount() == rows
        assert not self.edit(widget, 0, 'x')

    def test_plain_mode(self, widget):
        widget.set_mode('corrido')
        assert widget.text() == widget.result['text']
        assert widget.text_edit.isReadOnly()

    def test_result_without_times_is_editable(self, widget, qtbot):
        widget.set_result({'text': 'texto antigo'})
        assert not widget.text_edit.isReadOnly()
        with qtbot.waitSignal(widget.edited):
            widget.text_edit.setPlainText('texto corrigido')
        assert widget.result == {'text': 'texto corrigido', 'original_text': 'texto antigo'}

    def test_rename_speaker(self, widget, monkeypatch):
        for i, segment in enumerate(widget.result['segments']):
            segment['speaker'] = f'Orador {i % 2 + 1}'
        widget.set_result(widget.result)
        monkeypatch.setattr(QInputDialog, 'getItem', staticmethod(lambda *a: ('Orador 1', True)))
        monkeypatch.setattr(QInputDialog, 'getText', staticmethod(lambda *a, **k: ('Ana', True)))
        widget.speaker_btn.click()
        assert [self.cell(widget, i, COL_SPEAKER) for i in range(3)] == ['Ana', 'Orador 2', 'Ana']

    def test_search(self, widget):
        assert widget.find('CONTRATO') == [1]
        widget.go_to_match(1, 8)
        assert widget._selected_rows() == [1]
        widget.set_mode('corrido')
        assert widget.find('bom') == [0]

    def test_live_segments(self, widget):
        widget.begin_live()
        assert widget.model.rowCount() == 0
        for start in (0, 2, 4):
            widget.append_live({'start': start, 'end': start + 1, 'text': 'x'})
        assert widget.model.rowCount() == 3
        widget.append_live({'start': 0, 'end': 1, 'text': 'recomeço'})  # GPU falhou, CPU recomeçou
        assert widget.model.rowCount() == 1


class TestMainWindow:
    @pytest.fixture
    def window(self, qtbot, messages, monkeypatch):
        from speech_scribe.core import history
        monkeypatch.setattr(history, '_history', None)
        history.get_history().clear()
        from speech_scribe.gui.main_window import SpeechScribeProV3
        window = SpeechScribeProV3()
        window.engine = window.batch_widget.engine = FakeEngine()
        yield window
        window.close()

    @staticmethod
    def transcribe(window, qtbot, path):
        window.current_file = path
        window.start_transcription()
        qtbot.waitUntil(lambda: window.transcription_thread is None, timeout=5000)

    def test_transcribe_edit_and_reopen(self, window, qtbot, audio):
        self.transcribe(window, qtbot, audio('um'))
        assert window.transcript.model.rowCount() == 3
        window.transcript.model.setData(window.transcript.model.index(0, COL_TEXT), 'Boa tarde.')
        assert window._save_timer.isActive()

        self.transcribe(window, qtbot, audio('dois'))  # trocar de áudio grava o que estava pendente
        first = window.history.search('Boa tarde')[0]
        window._load_from_history(first)
        assert window.transcript.text().startswith('[00:00:00 - 00:00:02] Boa tarde.')
        assert window.transcription_result['segments'][0]['original_text'] == 'Bom dia um.'
        assert window.current_file.endswith('um.wav')

    def test_old_history_opens_as_text(self, window):
        record_id = window.history.add('C:/sumiu.mp3', 'texto antigo', language='pt')
        window._load_from_history(window.history.get(record_id))
        assert window.transcript.text() == 'texto antigo'
        window.transcript.text_edit.setPlainText('texto corrigido')
        window._flush_edits()
        assert window.history.get(record_id).text == 'texto corrigido'

    def test_preset_and_choices_reach_the_engine(self, window, qtbot, audio):
        window.preset_combo.setCurrentText('📄 Degravação')
        window.lang_combo.setCurrentText('pt')
        window.hotwords_edit.setText('Recife, IBGE')
        self.transcribe(window, qtbot, audio('um'))
        options = window.engine.options[0]
        assert (options.model, options.language, options.beam_size) == ('large-v3', 'pt', 10)
        assert (options.vad_threshold, options.hotwords) == (0.3, 'Recife, IBGE')

    def test_investigation_presets_choose_speaker_recognition(self, window):
        window.diarization.available = True
        window.diarization_check.setEnabled(True)
        window.diarization_check.setChecked(False)
        window.preset_combo.setCurrentText('🚔 Interrogatório / Oitiva')
        options = window._build_options()
        assert options.diarize and options.num_speakers is None and options.language == 'pt'
        assert 'número de pessoas' in window.status_label.text()

        window.preset_combo.setCurrentText('👥 Reunião')  # este não mexe na escolha
        assert window._build_options().diarize
        window.preset_combo.setCurrentText('💬 Áudio de WhatsApp')
        options = window._build_options()
        assert not options.diarize and options.model == 'large-v3-turbo'

    def test_investigation_needs_only_its_own_checkbox(self, window, monkeypatch):
        started = []
        monkeypatch.setattr(window.threads, 'start', started.append)
        window.transcription_result = make_result()
        for check in (window.sentiment_check, window.entities_check, window.keywords_check, window.summary_check,
                      window.topics_check, window.ollama_general_check, window.ollama_summary_check,
                      window.ollama_sentiment_check, window.ollama_keywords_check, window.use_ollama_check):
            check.setChecked(False)
        window.ollama_investigation_check.setChecked(True)
        assert window.use_ollama_check.isChecked()

        window._start_analysis()
        window.analysis_progress.close()
        thread = started[0]
        assert 'investigation' in thread.analysis_types
        assert thread.segments == window.transcription_result['segments']
        assert thread.segments is not window.transcription_result['segments']  # a edição na tela não interfere

    def test_cancel_restores_previous_result(self, window, qtbot, audio):
        self.transcribe(window, qtbot, audio('um'))
        window.engine.block.add('dois')
        window.current_file = audio('dois')
        window.start_transcription()
        qtbot.waitUntil(lambda: window.transcript.model.rowCount() == 1)
        started = time.time()
        window._cancel_transcription()
        assert time.time() - started < 0.2  # a janela não congela
        qtbot.waitUntil(lambda: window.transcription_thread is None)
        assert 'Bom dia um' in window.transcript.text()
        assert window.transcribe_btn.isEnabled() and not window.cancel_btn.isEnabled()

    def test_error_is_shown(self, window, qtbot, audio, messages):
        window.engine.fail.add('ruim')
        self.transcribe(window, qtbot, audio('ruim'))
        assert messages[-1][0] == 'critical' and 'falhou' in messages[-1][2]
        assert window.transcribe_btn.isEnabled()

    def queue(self, window, monkeypatch, paths):
        monkeypatch.setattr(QFileDialog, 'getOpenFileNames', staticmethod(lambda *a, **k: (paths, '')))
        window._queue_add_files()

    def test_queue_continues_after_error(self, window, qtbot, audio, messages, monkeypatch):
        self.queue(window, monkeypatch, [audio(n) for n in ('um', 'ruim', 'tres')])
        window.engine.fail.add('ruim')
        window._queue_start()
        qtbot.waitUntil(lambda: window._queue_current is None, timeout=5000)
        assert window.engine.calls == ['um', 'ruim', 'tres']
        assert [i['icon'] for i in window._queue_items] == ['✅', '❌', '✅']
        assert window.queue_list.item(1).text().startswith('❌')
        assert len(messages) == 1 and '2 de 3' in messages[0][2]

        window.engine.fail.clear()
        window._queue_start()  # só repete o que falhou
        qtbot.waitUntil(lambda: window._queue_current is None, timeout=5000)
        assert window.engine.calls[3:] == ['ruim']

        window._queue_open_item(window.queue_list.item(0))
        assert 'Bom dia um' in window.transcript.text()

    def test_queue_cancel_releases_buttons(self, window, qtbot, audio, monkeypatch):
        self.queue(window, monkeypatch, [audio('um'), audio('dois')])
        window.engine.block.add('um')
        window._queue_start()
        qtbot.waitUntil(lambda: window.engine.calls == ['um'])
        window._cancel_transcription()
        qtbot.waitUntil(lambda: window._queue_current is None, timeout=5000)
        assert window.engine.calls == ['um']
        assert [i['icon'] for i in window._queue_items] == ['⏳', '⏳']
        assert window.queue_start_btn.isEnabled() and window.queue_add_btn.isEnabled()

    def test_export_uses_corrected_text(self, window, qtbot, audio, tmp_path, monkeypatch):
        self.transcribe(window, qtbot, audio('um'))
        window.transcript.model.setData(window.transcript.model.index(1, COL_TEXT), 'Nada foi assinado.')
        from speech_scribe.gui import main_window
        monkeypatch.setattr(main_window.ExportDialog, 'exec', lambda self: QDialog.DialogCode.Accepted)
        monkeypatch.setattr(main_window.ExportDialog, 'format', lambda self: 'txt')
        target = tmp_path / 'saida.txt'
        monkeypatch.setattr(QFileDialog, 'getSaveFileName', staticmethod(lambda *a, **k: (str(target), '')))
        window._export_file()
        content = target.read_text('utf-8')
        assert '[00:00:03 - 00:00:07] Nada foi assinado.' in content
        assert 'Conferência: 0 de 3 frases conferidas, 1 corrigidas à mão' in content

    def test_translation_keeps_original_in_history(self, window, qtbot, audio, monkeypatch):
        self.transcribe(window, qtbot, audio('um'))
        window.user_settings.set_translation_accepted(True)
        window.translator.available = True
        monkeypatch.setattr(window.translator, 'translator', lambda source, target: SimpleNamespace(
            translate=lambda text: text.upper()))
        monkeypatch.setattr(QInputDialog, 'getItem', staticmethod(lambda *a: ('en - English', True)))
        window._translate_transcription()
        qtbot.waitUntil(lambda: window.transcription_result.get('translated_to') == 'en', timeout=5000)
        assert window.transcript.text().startswith('[00:00:00 - 00:00:02] BOM DIA UM.')
        assert [r.language for r in window.history.get_recent()] == ['pt→en', 'pt']

    def test_settings_survive_restart(self, window, qtbot):
        window.model_combo.setCurrentText('large-v3-turbo')
        window.lang_combo.setCurrentText('es')
        window.device_combo.setCurrentText('cpu')
        window.transcript.set_mode('paragrafo')
        window._apply_theme('light')
        assert window.hardware.optimizations['device'] == 'cpu'
        window._save_user_settings()

        from speech_scribe.gui.main_window import SpeechScribeProV3
        other = SpeechScribeProV3()
        assert other.model_combo.currentText() == 'large-v3-turbo'
        assert other.lang_combo.currentText() == 'es'
        assert other.hardware.optimizations['device'] == 'cpu'
        assert other.transcript.mode() == 'paragrafo'
        assert other.current_theme == 'light' and other.styleSheet() == window.styleSheet()
        other.close()

    def test_microphone_result_arrives_with_times(self, window):
        window._on_streaming_transcription(make_result('gravacao.wav', 'mic'))
        assert window.transcript.model.rowCount() == 3
        assert window.history.get_recent()[0].has_timing

    def test_batch_item_opens_once_in_history(self, window, audio):
        item = SimpleNamespace(result=make_result(audio('um'), 'lote'), record_id=None)
        window._open_batch_item(item)
        window._open_batch_item(item)
        assert len(window.history.get_recent()) == 1


class TestBatch:
    @pytest.fixture
    def batch(self, qtbot, messages):
        widget = BatchProcessorWidget(FakeEngine())
        qtbot.addWidget(widget)
        return widget

    @staticmethod
    def run(batch, qtbot):
        batch._start_processing()
        qtbot.waitUntil(batch.start_btn.isEnabled, timeout=5000)

    def test_same_file_enters_once(self, batch, audio):
        path = Path(audio('um'))
        batch._add_item(str(path))
        batch._add_item(path.as_posix())
        assert len(batch.items) == 1

    def test_second_run_goes_to_the_right_items(self, batch, qtbot, audio):
        batch._add_item(audio('um'))
        self.run(batch, qtbot)
        batch._add_item(audio('dois'))
        self.run(batch, qtbot)
        assert batch.engine.calls == ['um', 'dois']
        assert ['um' in batch.items[0].result['text'], 'dois' in batch.items[1].result['text']] == [True, True]

    def test_consolidated_file_has_times(self, batch, qtbot, audio, tmp_path):
        batch._add_item(audio('um'))
        self.run(batch, qtbot)
        content = next(tmp_path.glob('transcricoes_lote_*.txt')).read_text('utf-8')
        assert '[00:00:03 - 00:00:07] O contrato foi assinado.' in content

    def test_cancel_returns_item_to_pending(self, batch, qtbot, audio):
        batch._add_item(audio('um'))
        batch._add_item(audio('dois'))
        batch.engine.block.add('um')
        batch._start_processing()
        qtbot.waitUntil(lambda: batch.engine.calls == ['um'])
        batch._cancel_processing()
        qtbot.waitUntil(batch.start_btn.isEnabled, timeout=5000)
        assert [i.status for i in batch.items] == ['pending', 'pending']

    @pytest.mark.parametrize('fmt', ['json', 'srt', 'docx', 'csv'])
    def test_same_name_files_do_not_overwrite(self, batch, qtbot, audio, tmp_path, monkeypatch, messages, fmt):
        batch._add_item(audio('um'))
        self.run(batch, qtbot)
        output = tmp_path / 'saida'
        output.mkdir()
        monkeypatch.setattr(QFileDialog, 'getExistingDirectory', staticmethod(lambda *a, **k: str(output)))
        batch._export_individual(batch.items * 2, fmt)
        assert sorted(p.name for p in output.iterdir()) == [f'um (2).{fmt}', f'um.{fmt}']
        assert messages[-1][0] == 'information'


class TestMicrophone:
    def test_failed_transcription_keeps_recording(self, qtbot, audio):
        from speech_scribe.gui.streaming import StreamingWidget
        engine = FakeEngine()
        widget = StreamingWidget(engine)
        qtbot.addWidget(widget)
        path = audio('ruim')
        engine.fail.add('ruim')
        widget._on_recording_stopped(path)
        qtbot.waitUntil(lambda: path in widget.status_label.text(), timeout=5000)
        widget.cleanup()
        assert Path(path).exists()

    def test_finished_recording_is_sent_with_times_and_cleaned(self, qtbot, audio):
        from speech_scribe.gui.streaming import StreamingWidget
        widget = StreamingWidget(FakeEngine())
        qtbot.addWidget(widget)
        path = audio('voz')
        widget._on_recording_stopped(path)
        qtbot.waitUntil(lambda: widget.transcript.result is not None, timeout=5000)
        with qtbot.waitSignal(widget.transcription_ready) as signal:
            widget._use_transcription()
        assert len(signal.args[0]['segments']) == 3
        widget.cleanup()
        assert not Path(path).exists()
