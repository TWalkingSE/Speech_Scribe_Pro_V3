#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
⚠️ Exceções Customizadas - Speech Scribe Pro V3
Hierarquia de exceções para tratamento granular de erros
"""

from typing import Any, Dict, Optional


class SpeechScribeError(Exception):
    """
    Exceção base para todos os erros do Speech Scribe Pro.
    
    Todas as exceções customizadas devem herdar desta classe.
    """

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        """
        Inicializa a exceção.
        
        Args:
            message: Mensagem de erro descritiva
            details: Detalhes adicionais sobre o erro
        """
        super().__init__(message)
        self.message = message
        self.details = details or {}

    def __str__(self) -> str:
        if self.details:
            return f"{self.message} | Detalhes: {self.details}"
        return self.message

# ================================
# Erros de Transcrição
# ================================

class TranscriptionError(SpeechScribeError):
    """Erro base de transcrição"""
    pass


class ModelLoadError(TranscriptionError):
    """Erro ao carregar modelo de transcrição"""

    def __init__(self, model_name: str, reason: str, details: Optional[Dict[str, Any]] = None):
        message = f"Falha ao carregar modelo '{model_name}': {reason}"
        super().__init__(message, details)
        self.model_name = model_name
        self.reason = reason


class TranscriptionProcessError(TranscriptionError):
    """Erro durante o processo de transcrição"""

    def __init__(self, file_path: str, reason: str, details: Optional[Dict[str, Any]] = None):
        message = f"Erro ao transcrever '{file_path}': {reason}"
        super().__init__(message, details)
        self.file_path = file_path
        self.reason = reason


class TranscriptionCancelled(TranscriptionError):
    """O usuário cancelou. Não é uma falha."""

    def __init__(self):
        super().__init__("Transcrição cancelada")


class AudioExtractionError(TranscriptionError):
    """Erro ao extrair áudio de arquivo"""

    def __init__(self, file_path: str, reason: str, details: Optional[Dict[str, Any]] = None):
        message = f"Falha ao extrair áudio de '{file_path}': {reason}"
        super().__init__(message, details)
        self.file_path = file_path


# ================================
# Erros de Diarização
# ================================

class DiarizationError(SpeechScribeError):
    """Erro base na diarização"""
    pass


class DiarizationNotAvailableError(DiarizationError):
    """Diarização não está disponível"""

    def __init__(self, reason: str = "Dependências não instaladas ou token não configurado",
                 details: Optional[Dict[str, Any]] = None):
        message = f"Diarização não disponível: {reason}"
        super().__init__(message, details)


class DiarizationProcessError(DiarizationError):
    """Erro durante processo de diarização"""

    def __init__(self, file_path: str, reason: str, details: Optional[Dict[str, Any]] = None):
        message = f"Erro na diarização de '{file_path}': {reason}"
        super().__init__(message, details)
        self.file_path = file_path


# ================================
# Erros de Análise IA
# ================================

class AnalysisError(SpeechScribeError):
    """Erro base de análise"""
    pass


class OllamaError(AnalysisError):
    """Erro relacionado ao Ollama"""
    pass


class OllamaNotAvailableError(OllamaError):
    """Ollama não está disponível"""

    def __init__(self, details: Optional[Dict[str, Any]] = None):
        super().__init__("Ollama não está disponível. Verifique se o serviço está em execução.", details)


class OllamaModelNotFoundError(OllamaError):
    """Modelo Ollama não encontrado"""

    def __init__(self, model_name: str, details: Optional[Dict[str, Any]] = None):
        message = f"Modelo Ollama '{model_name}' não encontrado. Execute: ollama pull {model_name}"
        super().__init__(message, details)
        self.model_name = model_name


class OllamaRequestError(OllamaError):
    """Erro na requisição ao Ollama"""

    def __init__(self, reason: str, details: Optional[Dict[str, Any]] = None):
        message = f"Erro na requisição ao Ollama: {reason}"
        super().__init__(message, details)


__all__ = [
    # Base
    'SpeechScribeError',

    # Transcrição
    'TranscriptionError',
    'ModelLoadError',
    'TranscriptionProcessError',
    'TranscriptionCancelled',
    'AudioExtractionError',

    # Hardware

    # Diarização
    'DiarizationError',
    'DiarizationNotAvailableError',
    'DiarizationProcessError',

    # Análise
    'AnalysisError',
    'OllamaError',
    'OllamaNotAvailableError',
    'OllamaModelNotFoundError',
    'OllamaRequestError',

    # Arquivo

    # Configuração

    # Dependência

    # Handler
]
