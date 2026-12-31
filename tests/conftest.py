#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
🧪 Configuração do Pytest - Speech Scribe Pro V3
Fixtures e configurações compartilhadas
"""

import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

# Adicionar diretório raiz ao path
ROOT_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT_DIR))

# ================================
# Isolamento dos dados do usuário
# ================================
# Feito na importação, antes de qualquer módulo do app: histórico, logs e
# configurações dos testes ficam em uma pasta temporária, nunca na pasta real.
_REAL_HOME = Path.home()
os.environ.setdefault("HF_HOME", str(_REAL_HOME / ".cache" / "huggingface"))
_TEST_HOME = Path(tempfile.mkdtemp(prefix="speech_scribe_tests_"))
os.environ["USERPROFILE"] = str(_TEST_HOME)
os.environ["HOME"] = str(_TEST_HOME)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
atexit.register(shutil.rmtree, _TEST_HOME, ignore_errors=True)


@pytest.fixture(autouse=True)
def _isolate_user_settings(monkeypatch, tmp_path):
    """Troca o registro do Windows por um arquivo .ini descartável."""
    try:
        from PyQt6.QtCore import QSettings

        from speech_scribe.core import settings as settings_module
    except ImportError:
        yield
        return

    ini_path = str(tmp_path / "settings.ini")
    monkeypatch.setattr(
        settings_module, "QSettings",
        lambda *_args: QSettings(ini_path, QSettings.Format.IniFormat),
    )
    monkeypatch.setattr(settings_module, "_user_settings", None)
    yield

# ================================
# Fixtures Globais
# ================================

@pytest.fixture(autouse=True)
def _isolate_env_vars(monkeypatch):
    """Remove SPEECH_SCRIBE_* env vars para isolar testes do .env local."""
    for key in list(os.environ):
        if key.startswith("SPEECH_SCRIBE_"):
            monkeypatch.delenv(key, raising=False)


@pytest.fixture
def sample_text():
    """Texto de exemplo para testes"""
    return """
    Esta é uma transcrição de exemplo para testes automatizados.
    O Speech Scribe Pro V3 é um aplicativo de transcrição de áudio e vídeo.
    Ele utiliza inteligência artificial avançada para converter fala em texto.
    O sistema suporta múltiplos idiomas e pode identificar diferentes oradores.
    """


@pytest.fixture
def sample_transcription_result():
    """Resultado de transcrição de exemplo"""
    return {
        'text': 'Esta é uma transcrição de teste.',
        'segments': [
            {'start': 0.0, 'end': 2.5, 'text': 'Esta é uma'},
            {'start': 2.5, 'end': 5.0, 'text': 'transcrição de teste.'}
        ],
        'language': 'pt',
        'duration': 5.0,
        'processing_time': 1.2,
        'model_used': 'small',
        'device_used': 'cpu'
    }


@pytest.fixture
def temp_dir(tmp_path):
    """Diretório temporário para testes"""
    return tmp_path


@pytest.fixture
def mock_audio_path(temp_dir):
    """Caminho fictício para arquivo de áudio"""
    audio_file = temp_dir / "test_audio.mp3"
    audio_file.touch()  # Criar arquivo vazio
    return str(audio_file)


# ================================
# Markers Customizados
# ================================

def pytest_configure(config):
    """Configura markers customizados"""
    config.addinivalue_line(
        "markers", "slow: marca testes lentos (deselect com '-m \"not slow\"')"
    )
    config.addinivalue_line(
        "markers", "gpu: marca testes que requerem GPU"
    )
    config.addinivalue_line(
        "markers", "integration: marca testes de integração"
    )
    config.addinivalue_line(
        "markers", "unit: marca testes unitários"
    )


# ================================
# Hooks
# ================================

def pytest_collection_modifyitems(config, items):
    """Modifica itens coletados"""
    # Adicionar marker 'unit' para testes sem markers específicos
    for item in items:
        if not any(marker in item.keywords for marker in ['slow', 'gpu', 'integration']):
            item.add_marker(pytest.mark.unit)
