#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
🧪 Testes do Sistema de Exceções - Speech Scribe Pro V3
"""

from speech_scribe.core.exceptions import ModelLoadError, SpeechScribeError


class TestSpeechScribeError:
    """Testes para exceção base"""

    def test_basic_error(self):
        """Testa criação de erro básico"""
        error = SpeechScribeError("Erro de teste")

        assert str(error) == "Erro de teste"
        assert error.message == "Erro de teste"

    def test_error_with_details(self):
        """Testa erro com detalhes"""
        error = SpeechScribeError("Erro", details={'key': 'value'})

        assert 'key' in error.details
        assert "Detalhes:" in str(error)

class TestModelErrors:
    """Testes para erros de modelo"""

    def test_model_load_error(self):
        """Testa erro de carregamento de modelo"""
        error = ModelLoadError("large-v3", "Memória insuficiente")

        assert "large-v3" in str(error)
        assert "Memória insuficiente" in str(error)
        assert error.model_name == "large-v3"
