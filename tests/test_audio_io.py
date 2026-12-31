"""Testes da leitura de áudio. Os arquivos são gerados na hora com o PyAV."""

import hashlib
import wave

import numpy as np
import pytest

from speech_scribe.core.audio_io import file_sha256, load_audio, probe_audio
from speech_scribe.core.exceptions import AudioExtractionError

RATE = 16000


def tone(seconds, rate=RATE):
    return (np.sin(2 * np.pi * 440 * np.arange(int(seconds * rate)) / rate) * 12000).astype(np.int16)


def write_wav(path, samples, rate=RATE):
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(samples.tobytes())
    return path


def write_encoded(path, codec, blocks, rate=48000):
    """blocks: lista de (instante inicial em s, amostras). Permite atraso e lacunas."""
    import av
    from fractions import Fraction

    with av.open(str(path), 'w') as out:
        stream = out.add_stream(codec, rate=rate)
        stream.layout = 'mono'
        for start, samples in blocks:
            for i in range(0, len(samples) - 1023, 1024):
                frame = av.AudioFrame.from_ndarray(
                    (samples[i:i + 1024] / 32768).astype(np.float32).reshape(1, -1), format='fltp', layout='mono')
                frame.sample_rate = rate
                frame.time_base = Fraction(1, rate)
                frame.pts = int(start * rate) + i
                out.mux(stream.encode(frame))
        out.mux(stream.encode(None))
    return path


def loud_ranges(audio, threshold=0.05):
    """Primeiro e último instante com som em cada bloco separado por mais de 0,3 s"""
    loud = np.flatnonzero(np.abs(audio) > threshold) / RATE
    cuts = np.flatnonzero(np.diff(loud) > 0.3)
    starts = [loud[0], *loud[cuts + 1]]
    ends = [*loud[cuts], loud[-1]]
    return list(zip(starts, ends))


def test_wav_resampled_to_16k(tmp_path):
    path = write_wav(tmp_path / 'a.wav', tone(2, 44100), 44100)
    audio = load_audio(path)
    assert audio.dtype == np.float32
    assert len(audio) / RATE == pytest.approx(2.0, abs=0.01)
    assert 0.3 < np.abs(audio).max() <= 1.0
    assert probe_audio(path).duration == pytest.approx(2.0, abs=0.01)


@pytest.mark.parametrize('name', ['a.m4a', 'a.mp4', 'a.mkv'])
def test_formats_librosa_cannot_open(tmp_path, name):
    path = write_encoded(tmp_path / name, 'aac', [(0, tone(2, 48000))])
    assert len(load_audio(path)) / RATE == pytest.approx(2.0, abs=0.1)
    info = probe_audio(path)
    assert info.duration == pytest.approx(2.0, abs=0.1)
    assert info.codec == 'aac'


def test_whatsapp_audio(tmp_path):
    """Áudio de WhatsApp é Opus com extensão .opus: precisa ser aceito e lido"""
    from speech_scribe.core.config import AppConfig

    path = write_encoded(tmp_path / 'PTT-WA0001.opus', 'opus', [(0, tone(2, 48000))])
    assert '.opus' in AppConfig().supported_formats
    assert len(load_audio(path)) / RATE == pytest.approx(2.0, abs=0.1)


def test_gap_inside_file_keeps_later_times(tmp_path):
    """Gravação com lacuna: o que vem depois não pode ser adiantado"""
    path = write_encoded(tmp_path / 'gap.mkv', 'aac', [(0, tone(1, 48000)), (3, tone(1, 48000))])
    first, second = loud_ranges(load_audio(path))
    assert first[0] == pytest.approx(0, abs=0.1)
    assert second[0] == pytest.approx(3.0, abs=0.1)


def test_not_media_and_missing_file(tmp_path):
    bad = tmp_path / 'x.mp3'
    bad.write_text('isto não é áudio')
    with pytest.raises(AudioExtractionError):
        load_audio(bad)
    with pytest.raises(FileNotFoundError):
        probe_audio(tmp_path / 'nao_existe.wav')


def test_sha256(tmp_path):
    path = tmp_path / 'f.bin'
    path.write_bytes(b'abc' * 500000)
    assert file_sha256(path) == hashlib.sha256(b'abc' * 500000).hexdigest()
