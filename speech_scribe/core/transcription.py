import threading
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

from speech_scribe.core.audio_io import SAMPLE_RATE, file_sha256, load_audio, probe_audio
from speech_scribe.core.config import AppConfig
from speech_scribe.core.exceptions import (
    DiarizationError,
    ModelLoadError,
    TranscriptionCancelled,
    TranscriptionProcessError,
)
from speech_scribe.core.hardware import ModernHardwareDetector
from speech_scribe.core.timed_text import (
    FLAG_POSSIBLE_HALLUCINATION,
    SENTENCE_PAUSE,
    ends_sentence,
    plain_text,
    split_sentences,
)
from speech_scribe.utils.logger import logger

# Limites usados pelo próprio Whisper para desconfiar de um trecho.
_NO_SPEECH_LIMIT = 0.6
_LOGPROB_LIMIT = -1.0
_COMPRESSION_LIMIT = 2.4

_MAX_CACHED_MODELS = 2


@dataclass
class TranscriptionOptions:
    """Escolhas do usuário para uma transcrição. None = usar o valor do hardware."""
    model: str = "auto"
    language: str = "auto"
    beam_size: Optional[int] = None
    best_of: Optional[int] = None
    vad_filter: bool = True
    vad_threshold: float = 0.5
    hotwords: str = ""
    diarize: bool = False
    num_speakers: Optional[int] = None


def _noop(*_args):
    pass


class IntelligentTranscriptionEngine:
    """Motor de transcrição com cache de modelos, usado por toda a aplicação"""

    def __init__(self, config: AppConfig, hardware: ModernHardwareDetector):
        self.config = config
        self.hardware = hardware
        self.model_cache = {}
        self._cache_lock = threading.Lock()

    # ================================
    # Modelos
    # ================================

    def _load(self, model_name: str, device: str = "auto") -> Tuple[Any, str]:
        """Retorna o modelo e o dispositivo em que ele realmente está."""
        opts = self.hardware.optimizations
        if device == "auto":
            device = opts['device']

        model_kwargs: Dict[str, Any] = {'device': device}
        if device == "cuda":
            model_kwargs.update(
                compute_type=opts['compute_type'],
                device_index=opts.get('device_index', 0),
                num_workers=opts['num_workers'],
            )
        else:
            # float16 não existe na CPU
            model_kwargs.update(compute_type='int8', cpu_threads=opts['num_workers'])

        cache_key = (model_name, tuple(sorted(model_kwargs.items())))
        with self._cache_lock:
            if cache_key in self.model_cache:
                logger.info(f"Modelo {model_name} carregado do cache")
                return self.model_cache[cache_key], device

            try:
                from faster_whisper import WhisperModel

                if device == "cuda" and self.hardware.info['cuda_functional']:
                    self.hardware.optimize_gpu_memory()

                logger.info(f"Carregando modelo {model_name}: {model_kwargs}")
                model = WhisperModel(model_name, **model_kwargs)
            except Exception as e:
                logger.error(f"Erro ao carregar modelo em {device}: {e}")
                error = e
            else:
                while len(self.model_cache) >= _MAX_CACHED_MODELS:
                    self.model_cache.pop(next(iter(self.model_cache)))
                self.model_cache[cache_key] = model
                return model, device

        if device == "cuda":
            logger.warning("Tentando carregar o modelo na CPU...")
            return self._load(model_name, "cpu")
        raise ModelLoadError(model_name, str(error))

    def clear_models(self):
        """Libera os modelos da memória"""
        with self._cache_lock:
            self.model_cache.clear()

    # ================================
    # Transcrição
    # ================================

    def transcribe(
        self,
        audio_path: str,
        options: Optional[TranscriptionOptions] = None,
        diarizer=None,
        on_progress: Callable[[int], None] = _noop,
        on_status: Callable[[str], None] = _noop,
        on_segment: Callable[[dict], None] = _noop,
        is_cancelled: Callable[[], bool] = lambda: False,
    ) -> Dict[str, Any]:
        """
        Transcreve um arquivo de áudio ou vídeo.

        on_segment recebe cada trecho assim que fica pronto; o resultado final traz
        os segmentos remontados por frase. Levanta TranscriptionCancelled se
        is_cancelled() passar a ser verdadeiro.
        """
        options = options or TranscriptionOptions()
        model_name = options.model
        if model_name == "auto":
            model_name = self.hardware.optimizations['recommended_model']

        def check():
            if is_cancelled():
                raise TranscriptionCancelled()

        start_time = time.time()
        on_progress(2)
        on_status("Lendo o áudio...")
        info = probe_audio(audio_path)
        audio = load_audio(audio_path)
        check()

        speaker_turns: List[dict] = []
        diarization_error = None
        base = 5
        if options.diarize and diarizer is not None:
            on_status("Identificando oradores...")
            on_progress(base)
            try:
                speaker_turns = diarizer.process_diarization(
                    audio_path, audio=audio, num_speakers=options.num_speakers,
                    is_cancelled=is_cancelled,
                )
            except DiarizationError as e:
                # A transcrição continua valendo; o motivo vai para o resultado
                diarization_error = str(e)
                logger.error(diarization_error)
            base = 30
            on_progress(base)
        check()

        on_status(f"Carregando modelo {model_name}...")
        model, device = self._load(model_name)
        check()

        try:
            raw_segments, whisper_info = self._run_model(
                model, audio, options, base, on_progress, on_status, on_segment, check
            )
        except TranscriptionCancelled:
            raise
        except Exception as e:
            if device != "cuda" or not _is_gpu_error(e):
                raise TranscriptionProcessError(audio_path, str(e)) from e
            logger.warning(f"Falha na GPU ({e}); repetindo na CPU")
            on_status("Falha na GPU, repetindo na CPU...")
            self.clear_models()
            del model
            model, device = self._load(model_name, "cpu")
            raw_segments, whisper_info = self._run_model(
                model, audio, options, base, on_progress, on_status, on_segment, check
            )

        on_progress(95)
        snap_silent_words(raw_segments, audio)
        if speaker_turns:
            raw_segments = diarizer.merge_with_transcription(raw_segments, speaker_turns)
        segments = split_sentences(raw_segments)
        text = plain_text(segments)
        processing_time = time.time() - start_time

        result = {
            'text': text,
            'segments': segments,
            'language': whisper_info.language,
            'language_probability': float(whisper_info.language_probability),
            'duration': float(whisper_info.duration),
            'processing_time': processing_time,
            'model_used': model_name,
            'device_used': device,
            'diarization_enabled': bool(speaker_turns),
            'source': {
                'file': str(audio_path),
                'sha256': file_sha256(audio_path),
                'codec': info.codec,
                'sample_rate': info.sample_rate,
                'channels': info.channels,
                'transcribed_at': datetime.now().isoformat(timespec='seconds'),
            },
            'hardware_info': {
                'device': device,
                'gpu_name': (self.hardware.info.get('primary_gpu') or {}).get('name', 'N/A'),
                'beam_size': options.beam_size or self.hardware.optimizations['beam_size'],
                'best_of': options.best_of or self.hardware.optimizations['best_of'],
            },
            'performance_metrics': {
                'chars_per_second': len(text) / processing_time if processing_time > 0 else 0,
                'audio_duration': float(whisper_info.duration),
                'realtime_factor': whisper_info.duration / processing_time if processing_time > 0 else 0,
            },
        }
        if speaker_turns:
            result['speaker_segments'] = speaker_turns
            result['speaker_stats'] = diarizer.get_speaker_statistics(segments)
        if diarization_error:
            result['diarization_error'] = diarization_error

        logger.info(
            f"Transcrição concluída em {processing_time:.1f}s | {len(segments)} frases | "
            f"{result['performance_metrics']['realtime_factor']:.1f}x tempo real"
        )
        on_progress(100)
        return result

    def _run_model(self, model, audio, options: TranscriptionOptions, base: int,
                   on_progress, on_status, on_segment, check):
        """Executa o Whisper e converte cada trecho em dicts simples."""
        opts = self.hardware.optimizations
        on_status("Transcrevendo...")
        started = time.time()

        generator, info = model.transcribe(
            audio,
            language=None if options.language == "auto" else options.language,
            vad_filter=options.vad_filter,
            vad_parameters={'threshold': options.vad_threshold} if options.vad_filter else None,
            word_timestamps=True,
            beam_size=options.beam_size or opts['beam_size'],
            best_of=options.best_of or opts['best_of'],
            condition_on_previous_text=False,
            hotwords=options.hotwords.strip() or None,
        )

        segments = []
        for raw in generator:
            check()
            segment = _to_dict(raw)
            segments.append(segment)
            on_segment(segment)

            if info.duration > 0:
                done = min(1.0, segment['end'] / info.duration)
                on_progress(base + int(done * (94 - base)))
                if done > 0.02:
                    remaining = (time.time() - started) * (1 - done) / done
                    on_status(f"Transcrevendo... cerca de {int(remaining)}s restantes")
        check()
        return segments, info

def _is_gpu_error(error: Exception) -> bool:
    message = str(error).lower()
    return any(term in message for term in ("cuda", "cublas", "cudnn", "gpu", "out of memory"))


def snap_silent_words(segments: List[dict], audio: np.ndarray):
    """
    Corrige palavras que o Whisper marcou dentro de um silêncio.

    Ao pular pausas longas, ele às vezes deixa a primeira palavra da frase seguinte
    antes da pausa (ou a última depois dela). O áudio confirma: se o trecho marcado
    é muito mais baixo que o da palavra vizinha, a palavra é encostada nela.
    """
    words = [w for s in segments for w in s['words']]

    def level(word: dict) -> float:
        begin = int(word['start'] * SAMPLE_RATE)
        chunk = audio[begin:max(begin + 160, int(word['end'] * SAMPLE_RATE))]
        return float(np.sqrt(np.mean(np.square(chunk)))) if len(chunk) else 0.0

    def is_silent(word: dict, reference: dict) -> bool:
        return level(word) < 0.1 * level(reference)

    for word, following in reversed(list(zip(words, words[1:]))):
        if (following['start'] - word['end'] > SENTENCE_PAUSE
                and not ends_sentence(word['word']) and is_silent(word, following)):
            word['start'] = word['end'] = following['start']

    for previous, word in zip(words, words[1:]):
        if (word['start'] - previous['end'] > SENTENCE_PAUSE
                and not ends_sentence(previous['word']) and is_silent(word, previous)):
            word['start'] = word['end'] = previous['end']

    for segment in segments:
        if segment['words']:
            segment['start'] = segment['words'][0]['start']
            segment['end'] = max(w['end'] for w in segment['words'])


def _to_dict(raw) -> Dict[str, Any]:
    """Converte o segmento do faster-whisper em tipos que o JSON aceita."""
    segment: Dict[str, Any] = {
        'start': round(float(raw.start), 3),
        'end': round(float(raw.end), 3),
        'text': raw.text.strip(),
        'words': [
            {
                'start': round(float(w.start), 3),
                'end': round(float(w.end), 3),
                'word': w.word,
                'probability': round(float(w.probability), 3),
            }
            for w in (raw.words or [])
        ],
    }
    silent = raw.no_speech_prob > _NO_SPEECH_LIMIT and raw.avg_logprob < _LOGPROB_LIMIT
    if silent or raw.compression_ratio > _COMPRESSION_LIMIT:
        segment['flags'] = [FLAG_POSSIBLE_HALLUCINATION]
    return segment


__all__ = ['IntelligentTranscriptionEngine', 'TranscriptionOptions']
