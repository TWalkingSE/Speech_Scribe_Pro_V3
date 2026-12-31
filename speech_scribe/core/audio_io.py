#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
🔊 Leitura de áudio - Speech Scribe Pro V3
Porta de entrada única para qualquer arquivo de áudio ou vídeo.

Usa o PyAV diretamente porque o faster-whisper 1.2.1 chama `av.open` com um
parâmetro que o PyAV 19 removeu, e porque o librosa 1.0 não lê m4a nem vídeo.
"""

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Union

import numpy as np

from speech_scribe.core.exceptions import AudioExtractionError
from speech_scribe.utils.logger import logger

SAMPLE_RATE = 16_000

# Lacunas menores que isto são variação normal de carimbo de tempo, não silêncio.
_MIN_GAP_SECONDS = 0.25

PathLike = Union[str, Path]


@dataclass
class AudioInfo:
    """Dados do arquivo obtidos sem decodificar o áudio inteiro"""
    duration: float  # 0.0 quando o contêiner não informa
    codec: str
    sample_rate: int
    channels: int


def _open(path: PathLike):
    import av

    try:
        container = av.open(str(path), mode="r")
    except FileNotFoundError:
        raise
    except Exception as e:
        raise AudioExtractionError(str(path), f"formato não reconhecido ({e})") from e

    if not container.streams.audio:
        container.close()
        raise AudioExtractionError(str(path), "o arquivo não tem faixa de áudio")
    return container


def probe_audio(path: PathLike) -> AudioInfo:
    """Lê duração e formato. Levanta AudioExtractionError se não houver áudio."""
    import av

    with _open(path) as container:
        stream = container.streams.audio[0]
        duration = 0.0
        if container.duration:
            duration = container.duration / av.time_base
        elif stream.duration and stream.time_base:
            duration = float(stream.duration * stream.time_base)

        ctx = stream.codec_context
        return AudioInfo(
            duration=float(duration),
            codec=ctx.name,
            sample_rate=ctx.sample_rate or 0,
            channels=ctx.channels or 0,
        )


def load_audio(path: PathLike, sample_rate: int = SAMPLE_RATE) -> np.ndarray:
    """
    Decodifica para mono float32 na taxa pedida.

    Os instantes do resultado coincidem com os do player: atraso inicial da faixa
    e lacunas no meio do arquivo são preenchidos com silêncio.
    """
    import av

    resampler = av.AudioResampler(format="s16", layout="mono", rate=sample_rate)
    chunks = []
    total = 0
    bad_packets = 0

    def add(samples: np.ndarray):
        nonlocal total
        chunks.append(samples)
        total += len(samples)

    with _open(path) as container:
        stream = container.streams.audio[0]
        origin = (container.start_time or 0) / av.time_base
        duration = (container.duration or 0) / av.time_base

        # Pacote a pacote: um trecho corrompido não descarta o resto do arquivo.
        for packet in container.demux(stream):
            try:
                frames = packet.decode()
            except av.error.InvalidDataError:
                bad_packets += 1
                continue

            for frame in frames:
                if frame.pts is not None and frame.time is not None:
                    expected = frame.time - origin
                    gap = expected - total / sample_rate
                    if gap > _MIN_GAP_SECONDS and expected <= duration + 1:
                        add(np.zeros(int(gap * sample_rate), dtype=np.int16))
                for out in resampler.resample(frame):
                    add(out.to_ndarray().reshape(-1))

        for out in resampler.resample(None):
            add(out.to_ndarray().reshape(-1))

    if bad_packets:
        logger.warning(f"{bad_packets} trecho(s) corrompido(s) ignorado(s) em {Path(path).name}")
    if total == 0:
        raise AudioExtractionError(str(path), "nenhum áudio pôde ser lido")

    return np.concatenate(chunks).astype(np.float32) / 32768.0


def file_sha256(path: PathLike) -> str:
    """SHA-256 do arquivo original, para identificar o que foi transcrito."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


__all__ = ['SAMPLE_RATE', 'AudioInfo', 'probe_audio', 'load_audio', 'file_sha256']
