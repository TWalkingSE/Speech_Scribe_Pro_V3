#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
🔄 Threads - Speech Scribe Pro V3
Threads para processamento assíncrono com progresso real
"""

from typing import Any, Callable

from PyQt6.QtCore import QObject, QThread, pyqtSignal

from speech_scribe.core.exceptions import TranscriptionCancelled
from speech_scribe.core.transcription import TranscriptionOptions
from speech_scribe.utils.logger import logger


class ThreadKeeper(QObject):
    """
    Guarda uma referência a cada thread até ela terminar de verdade.

    Sem isso, substituir `self.thread` enquanto a anterior ainda encerra derruba o
    programa com "QThread: Destroyed while thread is still running".
    """

    _running = set()  # de todas as telas

    def __init__(self):
        super().__init__()
        self._threads = set()

    def start(self, thread: QThread):
        self._threads.add(thread)
        self._running.add(thread)
        thread.finished.connect(self._release)
        thread.start()

    def _release(self):
        thread = self.sender()
        if thread in self._threads:
            thread.wait()
            self._threads.discard(thread)
            self._running.discard(thread)

    @classmethod
    def any_running(cls) -> bool:
        return any(thread.isRunning() for thread in cls._running)

    def stop_all(self, timeout_ms: int = 5000):
        """Pede o cancelamento de tudo e espera. Usado ao fechar o programa."""
        threads = list(self._threads)
        for thread in threads:
            if hasattr(thread, 'cancel'):
                thread.cancel()
        for thread in threads:
            if not thread.wait(timeout_ms):
                logger.warning(f"{type(thread).__name__} não encerrou a tempo")


class TranscriptionThread(QThread):
    """Transcreve um arquivo em segundo plano, com diarização opcional"""
    progress = pyqtSignal(int)
    status = pyqtSignal(str)
    segment_ready = pyqtSignal(dict)  # Trecho pronto, antes do fim da transcrição
    completed = pyqtSignal(dict)
    cancelled = pyqtSignal()
    error = pyqtSignal(str)

    def __init__(self, file_path: str, options: TranscriptionOptions, engine, diarization=None):
        super().__init__()
        self.file_path = file_path
        self.options = options
        self.engine = engine
        self.diarization = diarization
        self._is_cancelled = False

    def cancel(self):
        """Pede o cancelamento; o sinal 'cancelled' avisa quando parar"""
        self._is_cancelled = True

    def run(self):
        try:
            result = self.engine.transcribe(
                self.file_path,
                self.options,
                diarizer=self.diarization,
                on_progress=self.progress.emit,
                on_status=self.status.emit,
                on_segment=self.segment_ready.emit,
                is_cancelled=lambda: self._is_cancelled,
            )
        except TranscriptionCancelled:
            self.cancelled.emit()
        except Exception as e:
            logger.error(f"Erro na transcrição: {e}")
            self.error.emit(str(e))
        else:
            self.completed.emit(result)


class FunctionWorker(QThread):
    """
    Executa uma função demorada fora da interface.

    A função recebe o próprio worker: use worker.status.emit(...) para informar o
    andamento e worker.is_cancelled() para saber se deve parar.
    """
    succeeded = pyqtSignal(object)
    failed = pyqtSignal(str)
    cancelled = pyqtSignal()
    status = pyqtSignal(str)

    def __init__(self, function: Callable[['FunctionWorker'], Any]):
        super().__init__()
        self._function = function
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def is_cancelled(self) -> bool:
        return self._is_cancelled

    def run(self):
        try:
            value = self._function(self)
        except TranscriptionCancelled:
            self.cancelled.emit()
        except Exception as e:
            logger.error(f"Erro em segundo plano: {e}")
            self.failed.emit(str(e))
        else:
            if self._is_cancelled:
                self.cancelled.emit()
            else:
                self.succeeded.emit(value)


class AnalysisThread(QThread):
    """Thread para análise com Ollama sem bloquear a UI"""
    progress = pyqtSignal(int)
    completed = pyqtSignal(dict)
    error = pyqtSignal(str)
    status = pyqtSignal(str)

    def __init__(self, analyzer, text, selected_model, analysis_types, basic_analyses, timed_text=None,
                 segments=None):
        """
        Args:
            timed_text: Texto com tempos e oradores, usado na ata
            segments: Frases da transcrição, usadas na análise investigativa
        """
        super().__init__()
        self.timed_text = timed_text or text
        self.segments = segments or []
        self.analyzer = analyzer
        self.text = text
        self.selected_model = selected_model
        self.analysis_types = analysis_types
        self.basic_analyses = basic_analyses
        self._is_cancelled = False

    def cancel(self):
        """Interrompe antes da próxima análise e descarta o resultado"""
        self._is_cancelled = True

    def run(self):
        """Executa análise em thread separada"""
        try:
            results = {}

            # Análises básicas (rápidas, sem IA)
            if self.basic_analyses:
                self.status.emit("Executando análises básicas...")
                self.progress.emit(10)
                basic_results = self.analyzer.analyze_transcription(
                    self.text, self.basic_analyses
                )
                results.update(basic_results)

            self.progress.emit(30)

            # Análise com Ollama
            if self.analysis_types and self.analyzer.ollama_available and self.analyzer.ollama_analyzer:
                manager = self.analyzer.ollama_analyzer.manager

                # Pré-carregar modelo na GPU antes de iniciar análises
                model_to_load = self.selected_model
                if not model_to_load:
                    model_to_load = manager.get_best_available_model(self.analysis_types[0])

                if model_to_load:
                    self.status.emit(f"Carregando {model_to_load} na GPU...")
                    gpu_status = manager.preload_model_gpu(model_to_load)

                    if gpu_status.get("loaded"):
                        processor = gpu_status.get("processor", "?")
                        context_length = gpu_status.get("context_length", "?")
                        warning = gpu_status.get("warning", "")
                        if warning:
                            self.status.emit(f"GPU: {processor} | ctx={context_length} - Modelo/contexto excedem VRAM")
                        else:
                            self.status.emit(f"GPU: {processor} | ctx={context_length}")

                total = len(self.analysis_types)
                for i, analysis_type in enumerate(self.analysis_types):
                    if self._is_cancelled:
                        return
                    pct = 30 + int(60 * (i / total))
                    self.progress.emit(pct)

                    if analysis_type == 'investigation':
                        try:
                            results['investigation'] = manager.investigate(
                                self.segments, self.selected_model,
                                is_cancelled=lambda: self._is_cancelled, on_status=self.status.emit,
                            )
                        except TranscriptionCancelled:
                            return
                        except Exception as e:
                            logger.error(f"Erro na análise investigativa: {e}")
                            results['investigation'] = {'error': str(e)}
                        continue

                    self.status.emit(f"Ollama: analisando {analysis_type}...")
                    try:
                        result = self.analyzer.ollama_analyzer.manager.analyze_transcription(
                            self.timed_text if analysis_type == 'minutes' else self.text,
                            model_name=self.selected_model,
                            analysis_type=analysis_type,
                            is_cancelled=lambda: self._is_cancelled,
                            on_status=self.status.emit,
                        )
                        if 'ollama_analysis' not in results:
                            results['ollama_analysis'] = {
                                'model_used': result.get('model_used', 'N/A'),
                                'analyses': {}
                            }
                        results['ollama_analysis']['analyses'][analysis_type] = result
                        results['ollama_analysis']['model_used'] = result.get('model_used', 'N/A')
                    except TranscriptionCancelled:
                        return
                    except Exception as e:
                        logger.error(f"Erro na análise Ollama '{analysis_type}': {e}")
                        if 'ollama_analysis' not in results:
                            results['ollama_analysis'] = {'analyses': {}}
                        results['ollama_analysis']['analyses'][analysis_type] = {'error': str(e)}

            if self._is_cancelled:
                return
            self.progress.emit(95)
            self.completed.emit(results)

        except Exception as e:
            logger.error(f"Erro na thread de análise: {e}")
            self.error.emit(str(e))
