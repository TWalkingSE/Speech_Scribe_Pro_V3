"""Análise investigativa na janela: opção, relatório, reprodução do trecho e exportação."""

import json
from types import SimpleNamespace

import pytest

pytest.importorskip("PyQt6")
pytest.importorskip("pytestqt")

from PyQt6.QtCore import QUrl
from PyQt6.QtWidgets import QFileDialog, QMessageBox, QTextBrowser

from speech_scribe.core.exceptions import OllamaNotAvailableError, TranscriptionCancelled
from speech_scribe.gui.analysis_dialog import AnalysisResultsDialog
from speech_scribe.gui.audio_player import AudioPlayerWidget
from speech_scribe.gui.threads import AnalysisThread

SEGMENTS = [
    {'start': 0.0, 'end': 2.0, 'text': "Conhece o Beto?", 'words': [], 'speaker': "Delegada"},
    {'start': 3.0, 'end': 5.5, 'text': "Nunca conversei com ele.", 'words': [], 'speaker': "Daniel"},
]
REPORT = {
    'itens': {'contradicoes': [{
        'item': "Beto", 'detalhe': "nega e depois admite", 'avisos': [],
        'trechos': [{'inicio': 3.0, 'fim': 5.5, 'orador': "Daniel", 'texto': "Nunca conversei com ele."}],
    }]},
    'notas': [], 'frases': 2, 'model_used': "modelo-x",
}


class FakeManager:
    """Ollama simulado"""

    def __init__(self, answer):
        self.answer, self.calls = answer, []

    def get_best_available_model(self, analysis_type):
        return "modelo-x"

    def preload_model_gpu(self, model):
        return {}

    def investigate(self, segments, model_name, is_cancelled, on_status):
        self.calls.append((segments, model_name))
        on_status("Investigativa: levantando dados...")
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def run_thread(answer):
    manager = FakeManager(answer)
    analyzer = SimpleNamespace(ollama_available=True, ollama_analyzer=SimpleNamespace(manager=manager))
    thread = AnalysisThread(analyzer, "texto", None, ['investigation'], [], segments=SEGMENTS)
    results = []
    thread.completed.connect(results.append)
    thread.run()  # no próprio teste, sem iniciar a thread
    return manager, results


def test_thread_sends_the_sentences_and_returns_the_report(qtbot):
    manager, results = run_thread(REPORT)
    assert manager.calls == [(SEGMENTS, None)]
    assert results == [{'investigation': REPORT}]


def test_ollama_failure_is_shown_and_cancel_returns_nothing(qtbot):
    _, results = run_thread(OllamaNotAvailableError())
    assert "Ollama" in results[0]['investigation']['error']
    dialog = AnalysisResultsDialog(results[0])
    qtbot.addWidget(dialog)
    assert not dialog.findChildren(QTextBrowser)
    assert "Erro" in dialog._as_text()

    assert run_thread(TranscriptionCancelled())[1] == []


@pytest.fixture
def dialog(qtbot):
    dialog = AnalysisResultsDialog({'investigation': REPORT}, None, {'text': "x", 'segments': SEGMENTS})
    qtbot.addWidget(dialog)
    return dialog


def test_clicking_a_time_asks_to_play_the_excerpt(dialog, qtbot):
    view = dialog.findChild(QTextBrowser)
    assert "Nunca conversei com ele." in view.toPlainText()
    with qtbot.waitSignal(dialog.play_requested) as signal:
        view.anchorClicked.emit(QUrl("ouvir:3.0:5.5"))
    assert signal.args == [3.0, 5.5]


@pytest.mark.parametrize("extension", ["docx", "json", "txt"])
def test_export(dialog, tmp_path, monkeypatch, extension):
    path = tmp_path / f"analise.{extension}"
    offered = []

    def ask_name(_parent, _title, default, filters):
        offered.append((default, filters))
        return str(path), ""

    monkeypatch.setattr(QFileDialog, 'getSaveFileName', staticmethod(ask_name))
    monkeypatch.setattr(QMessageBox, 'information', staticmethod(lambda *a: None))
    monkeypatch.setattr(QMessageBox, 'critical', staticmethod(lambda *a: pytest.fail(a[2])))
    dialog._export_results()

    assert offered[0][0].endswith(".docx") and offered[0][1].startswith("Word")
    if extension == "docx":
        from docx import Document
        content = ' '.join(c.text for t in Document(str(path)).tables for r in t.rows for c in r.cells)
    else:
        content = path.read_text(encoding='utf-8')
    assert "Nunca conversei com ele." in content
    if extension == "json":
        assert json.loads(content)['investigation']['model_used'] == "modelo-x"


def test_excerpt_pauses_at_its_end(qtbot, monkeypatch):
    player = AudioPlayerWidget()
    qtbot.addWidget(player)
    actions = []
    monkeypatch.setattr(player, 'player', SimpleNamespace(
        play=lambda: actions.append("play"), pause=lambda: actions.append("pause"), stop=lambda: None,
        setPosition=lambda p: actions.append(p), position=lambda: 4000, duration=lambda: 10000,
        mediaStatus=lambda: None,
    ))
    player.play_range(3.0, 5.5)
    assert actions == [3000, "play"]
    for position in (9000, 3000, 5400):  # 9000: posição antiga, de antes do salto
        player._on_position_changed(position)
    assert "pause" not in actions
    player._on_position_changed(5500)
    assert actions[-1] == "pause"

    # Mexer no player durante o trecho devolve o controle a quem está ouvindo
    player.play_range(3.0, 5.5)
    player._on_position_changed(3100)
    player.skip(5000)
    player._on_position_changed(9000)
    assert actions[-1] != "pause"
