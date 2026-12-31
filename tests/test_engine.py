"""Testes do motor com um Whisper simulado: sem download e sem GPU."""

import json
from types import SimpleNamespace

import numpy as np
import pytest

from speech_scribe.core.config import AppConfig
from speech_scribe.core.diarization import SpeakerDiarization
from speech_scribe.core.exceptions import (
    AudioExtractionError,
    DiarizationNotAvailableError,
    ModelLoadError,
    TranscriptionCancelled,
)
from speech_scribe.core.transcription import (
    IntelligentTranscriptionEngine,
    TranscriptionOptions,
    snap_silent_words,
)
from tests.test_audio_io import tone, write_wav


def raw_segment(start, text, step=0.4, **extra):
    words = [SimpleNamespace(start=np.float64(start + i * step), end=np.float64(start + (i + 1) * step),
                             word=' ' + t, probability=np.float64(0.9)) for i, t in enumerate(text.split())]
    values = {'no_speech_prob': 0.0, 'avg_logprob': -0.2, 'compression_ratio': 1.0, **extra}
    return SimpleNamespace(start=start, end=words[-1].end, text=' ' + text, words=words, **values)


class FakeWhisper:
    created = []
    fail_load_on = ()
    fail_run_on = ()

    def __init__(self, name, **kwargs):
        if kwargs['device'] in self.fail_load_on:
            raise RuntimeError('CUDA failed')
        self.kwargs = kwargs
        self.calls = []
        FakeWhisper.created.append(self)

    def transcribe(self, audio, **kwargs):
        assert isinstance(audio, np.ndarray)
        self.calls.append(kwargs)

        def generate():
            if self.kwargs['device'] in self.fail_run_on:
                raise RuntimeError('CUDA out of memory')
            yield raw_segment(0.0, 'Bom dia. Vamos')
            yield raw_segment(1.2, 'começar.')

        return generate(), SimpleNamespace(language='pt', language_probability=0.99, duration=3.0)


@pytest.fixture
def engine(monkeypatch):
    import faster_whisper
    monkeypatch.setattr(faster_whisper, 'WhisperModel', FakeWhisper)
    FakeWhisper.created, FakeWhisper.fail_load_on, FakeWhisper.fail_run_on = [], (), ()
    hardware = SimpleNamespace(
        info={'cuda_functional': False, 'primary_gpu': None},
        optimizations={'num_workers': 2, 'device': 'cuda', 'device_index': 1, 'compute_type': 'float16',
                       'beam_size': 8, 'best_of': 5, 'recommended_model': 'small'},
    )
    return IntelligentTranscriptionEngine(AppConfig(), hardware)


@pytest.fixture
def audio(tmp_path):
    return str(write_wav(tmp_path / 'a.wav', tone(3)))


def test_result_is_json_ready_and_split_by_sentence(engine, audio):
    live, progress = [], []
    result = engine.transcribe(audio, on_segment=live.append, on_progress=progress.append)
    json.dumps(result)
    assert [s['text'] for s in result['segments']] == ['Bom dia.', 'Vamos começar.']
    assert result['text'] == 'Bom dia. Vamos começar.'
    assert len(live) == 2
    assert progress == sorted(progress) and progress[-1] == 100
    assert len(result['source']['sha256']) == 64
    assert result['model_used'] == 'small'


def test_options_reach_the_model(engine, audio):
    engine.transcribe(audio, TranscriptionOptions(
        model='tiny', language='pt', beam_size=1, best_of=2, vad_threshold=0.3, hotwords=' Recife '))
    model = FakeWhisper.created[0]
    assert model.kwargs['device_index'] == 1
    call = model.calls[0]
    assert (call['language'], call['beam_size'], call['best_of']) == ('pt', 1, 2)
    assert call['vad_parameters'] == {'threshold': 0.3}
    assert call['hotwords'] == 'Recife'


def test_gpu_load_failure_uses_cpu_with_int8(engine, audio):
    FakeWhisper.fail_load_on = ('cuda',)
    assert engine.transcribe(audio)['device_used'] == 'cpu'
    assert FakeWhisper.created[0].kwargs['compute_type'] == 'int8'


def test_gpu_failure_midway_retries_once_on_cpu(engine, audio):
    FakeWhisper.fail_run_on = ('cuda',)
    result = engine.transcribe(audio)
    assert result['device_used'] == 'cpu'
    assert [m.kwargs['device'] for m in FakeWhisper.created] == ['cuda', 'cpu']


def test_load_failure_everywhere(engine, audio):
    FakeWhisper.fail_load_on = ('cuda', 'cpu')
    with pytest.raises(ModelLoadError):
        engine.transcribe(audio)


def test_models_are_reused_and_limited(engine):
    first = engine._load('tiny')[0]
    assert engine._load('tiny')[0] is first
    engine._load('base')
    engine._load('small')
    assert len(engine.model_cache) == 2


def test_cancel(engine, audio):
    live = []
    with pytest.raises(TranscriptionCancelled):
        engine.transcribe(audio, on_segment=live.append, is_cancelled=lambda: bool(live))
    assert len(live) == 1


def test_invalid_file(engine, tmp_path):
    bad = tmp_path / 'b.mp3'
    bad.write_text('nada')
    with pytest.raises(AudioExtractionError):
        engine.transcribe(str(bad))


def test_diarization_failure_keeps_transcription(engine, audio):
    class Broken:
        def process_diarization(self, *_a, **_k):
            raise DiarizationNotAvailableError('sem acesso')

    result = engine.transcribe(audio, TranscriptionOptions(diarize=True), diarizer=Broken())
    assert result['text'] and not result['diarization_enabled']
    assert 'sem acesso' in result['diarization_error']


def test_hallucination_flag():
    from speech_scribe.core.transcription import _to_dict
    assert _to_dict(raw_segment(0, 'Legendas por fulano', no_speech_prob=0.9, avg_logprob=-1.5))['flags']
    assert 'flags' not in _to_dict(raw_segment(0, 'Fala normal'))


class TestSnapSilentWords:
    """Caso real: 'O' marcado antes de uma pausa de 3 s, e o resto da frase depois dela"""

    @staticmethod
    def make(items):
        words = [{'start': s, 'end': e, 'word': w, 'probability': 1.0} for s, e, w in items]
        return [{'start': words[0]['start'], 'end': words[-1]['end'], 'text': '', 'words': words}]

    @pytest.fixture
    def samples(self):
        samples = np.zeros(16000 * 10, dtype=np.float32)
        samples[0:32000] = samples[80000:128000] = 0.3  # fala em 0-2 s e 5-8 s
        return samples

    def test_first_word_moves_to_the_speech(self, samples):
        segments = self.make([(1, 2, ' dia.'), (2.5, 3, ' O'), (5, 6, ' primeiro')])
        snap_silent_words(segments, samples)
        assert segments[0]['words'][1]['start'] == 5
        assert segments[0]['words'][0]['end'] == 2

    def test_last_word_moves_back(self, samples):
        segments = self.make([(1, 2, ' boa'), (4, 4.5, ' noite.')])
        snap_silent_words(segments, samples)
        assert segments[0]['words'][1]['start'] == 2

    def test_real_word_before_a_pause_is_untouched(self, samples):
        segments = self.make([(1, 2, ' eu'), (5, 6, ' acho')])
        snap_silent_words(segments, samples)
        assert segments[0]['words'][0]['start'] == 1


class TestDiarizationMerge:
    @pytest.fixture
    def diarizer(self):
        return SpeakerDiarization()

    def test_words_get_speaker_and_no_false_attribution(self, diarizer):
        turns = [{'start': 0, 'end': 1, 'speaker': 'A'}, {'start': 1, 'end': 2, 'speaker': 'B'}]
        words = [{'start': 0.1, 'end': 0.5, 'word': ' oi'}, {'start': 1.1, 'end': 1.5, 'word': ' olá'},
                 {'start': 9.0, 'end': 9.5, 'word': ' longe'}]
        merged = diarizer.merge_with_transcription([{'start': 0, 'end': 9.5, 'text': 'x', 'words': words}], turns)
        assert [w['speaker'] for w in merged[0]['words']] == ['A', 'B', '']

    def test_isolated_word_is_smoothed(self, diarizer):
        turns = [{'start': 0, 'end': 1, 'speaker': 'A'}, {'start': 1, 'end': 1.4, 'speaker': 'B'},
                 {'start': 1.4, 'end': 3, 'speaker': 'A'}]
        words = [{'start': i * 0.5, 'end': i * 0.5 + 0.4, 'word': ' x'} for i in range(5)]
        merged = diarizer.merge_with_transcription([{'start': 0, 'end': 3, 'text': 'x', 'words': words}], turns)
        assert {w['speaker'] for w in merged[0]['words']} == {'A'}

    def test_pyannote4_output(self, diarizer, monkeypatch):
        turn = SimpleNamespace(start=0.0, end=1.0)
        annotation = SimpleNamespace(itertracks=lambda yield_label: [(turn, None, 'SPEAKER_07')])
        seen = {}

        def pipeline(source, **kwargs):
            seen.update(kwargs, shape=tuple(source['waveform'].shape))
            return SimpleNamespace(exclusive_speaker_diarization=annotation)

        monkeypatch.setattr(diarizer, 'available', True)
        monkeypatch.setattr(diarizer, 'pipeline', pipeline)
        turns = diarizer.process_diarization('a.wav', audio=np.zeros(1600, np.float32), num_speakers=2)
        assert turns[0]['speaker'] == 'Orador 1'
        assert seen['num_speakers'] == 2 and seen['shape'] == (1, 1600)

    def test_gated_model_message(self, diarizer):
        message = diarizer._explain([RuntimeError('403 Client Error: gated repo')])
        assert 'aceite os termos' in message


class TestSpeakerTokenMessage:
    """O motivo da recusa decide o que a pessoa precisa fazer"""

    @pytest.mark.parametrize('status, access, expected', [
        (401, None, 'venceu'),
        (None, {'role': 'fineGrained', 'fineGrained': {'canReadGatedRepos': False}}, 'não tem permissão'),
        (None, {'role': 'fineGrained', 'fineGrained': {'canReadGatedRepos': True}}, 'recusou o acesso'),
        (None, {'role': 'read'}, 'recusou o acesso'),
    ])
    def test_reason_matches_what_the_user_must_do(self, monkeypatch, status, access, expected):
        import types

        import huggingface_hub
        pyannote_audio = pytest.importorskip('pyannote.audio')
        from speech_scribe.core.diarization import SpeakerDiarization

        class Api:
            def whoami(self, token):
                if status:
                    error = OSError('Invalid user token.')
                    error.response = types.SimpleNamespace(status_code=status)
                    raise error
                return {'auth': {'accessToken': access}}

        monkeypatch.setenv('HUGGINGFACE_TOKEN', 'hf_teste')
        monkeypatch.setattr(huggingface_hub, 'HfApi', Api)
        monkeypatch.setattr(pyannote_audio, 'Pipeline',
                            types.SimpleNamespace(from_pretrained=lambda name, token: None))

        with pytest.raises(DiarizationNotAvailableError, match=expected):
            SpeakerDiarization()._load_pipeline()
