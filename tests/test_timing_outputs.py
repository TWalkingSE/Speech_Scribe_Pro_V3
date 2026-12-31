"""Exportação, histórico, tradução e legendas em vídeo com temporização."""

import json
import shutil
import sqlite3
import subprocess

import pytest

from speech_scribe.core.exporters import get_export_manager
from speech_scribe.core.history import TranscriptionHistory
from speech_scribe.core.timed_text import set_segment_text
from speech_scribe.core.translator import TranscriptionTranslator


@pytest.fixture
def result():
    return {
        'text': 'Olá, <b>mundo</b>. Até logo.',
        'language': 'pt', 'duration': 65.0, 'model_used': 'small',
        'source': {'file': 'C:/casos/audio 1.m4a', 'sha256': 'ab' * 32, 'transcribed_at': '2026-12-29T10:00:00'},
        'segments': [
            {'start': 3.0, 'end': 7.2, 'text': 'Olá, <b>mundo</b>.', 'speaker': 'Orador 1',
             'confidence': 0.4, 'flags': ['baixa_confianca'],
             'words': [{'start': 3.0, 'end': 4.0, 'word': ' Olá,', 'probability': 0.4},
                       {'start': 4.0, 'end': 7.2, 'word': ' <b>mundo</b>.', 'probability': 0.4}]},
            {'start': 61.16, 'end': 63.0, 'text': 'Até logo.', 'speaker': '', 'reviewed': True},
        ],
    }


def export(result, tmp_path, fmt, **options):
    outcome = get_export_manager().export(result, tmp_path / f'saida.{fmt}', fmt, **options)
    assert outcome.success, outcome.error
    return tmp_path / f'saida.{fmt}'


class TestExport:
    def test_txt_with_and_without_times(self, result, tmp_path):
        assert export(result, tmp_path, 'txt').read_text('utf-8') == result['text']
        text = export(result, tmp_path, 'txt', include_timestamps=True).read_text('utf-8')
        assert text.splitlines()[0] == '[00:00:03 - 00:00:07] Orador 1: Olá, <b>mundo</b>.'
        assert text.splitlines()[1] == '[00:01:01 - 00:01:03] Não identificado: Até logo.'

    def test_txt_header(self, result, tmp_path):
        text = export(result, tmp_path, 'txt', include_metadata=True).read_text('utf-8')
        assert 'SHA-256: ' + 'ab' * 32 in text
        assert 'Conferência: 1 de 2 frases conferidas, 0 corrigidas à mão' in text

    def test_docx_table_and_doubt_mark(self, result, tmp_path):
        from docx import Document
        doc = Document(export(result, tmp_path, 'docx', include_timestamps=True, mark_doubts=True))
        header, body = doc.tables
        assert ['SHA-256', 'ab' * 32] in [[c.text for c in r.cells] for r in header.rows]
        rows = [[c.text for c in r.cells] for r in body.rows]
        assert rows[0] == ['Tempo', 'Orador', 'Fala']
        assert rows[1] == ['00:00:03 - 00:00:07', 'Orador 1', 'Olá, <b>mundo</b>.']
        assert body.rows[1].cells[2].paragraphs[0].runs[0].font.highlight_color is not None
        assert body.rows[2].cells[2].paragraphs[0].runs[0].font.highlight_color is None

    def test_doubt_mark_leaves_after_correction(self, result, tmp_path):
        from docx import Document
        set_segment_text(result['segments'][0], 'Olá, Raimundo.')
        doc = Document(export(result, tmp_path, 'docx', include_timestamps=True, mark_doubts=True))
        assert doc.tables[1].rows[1].cells[2].paragraphs[0].runs[0].font.highlight_color is None

    def test_html_is_escaped(self, result, tmp_path):
        html = export(result, tmp_path, 'html').read_text('utf-8')
        assert '<b>mundo' not in html and '&lt;b&gt;mundo' in html

    def test_csv_opens_in_excel(self, result, tmp_path):
        raw = export(result, tmp_path, 'csv').read_bytes()
        assert raw.startswith(b'\xef\xbb\xbf')
        assert '2,00:01:01.160,00:01:03.000,Não identificado,Até logo.' in raw.decode('utf-8-sig')

    def test_json_round_trip(self, result, tmp_path):
        data = json.loads(export(result, tmp_path, 'json').read_text('utf-8'))
        assert data['transcription'] == result

    def test_subtitles(self, result, tmp_path):
        assert '00:01:01,160 --> 00:01:03,000' in export(result, tmp_path, 'srt').read_text('utf-8')
        assert export(result, tmp_path, 'vtt').read_text('utf-8').startswith('WEBVTT')

    def test_subtitle_without_times_explains_why(self, tmp_path):
        outcome = get_export_manager().export({'text': 'só texto'}, tmp_path / 'x.srt', 'srt')
        assert not outcome.success and 'não tem tempos' in outcome.error

    def test_name_with_dot_is_not_cut(self, result, tmp_path):
        outcome = get_export_manager().export(result, tmp_path / 'reunião 12.05', 'txt')
        assert outcome.output_path.endswith('reunião 12.05.txt')


class TestHistory:
    OLD_SCHEMA = '''CREATE TABLE transcriptions (id INTEGER PRIMARY KEY AUTOINCREMENT, file_path TEXT,
        file_name TEXT, text TEXT, language TEXT, model TEXT, duration_seconds REAL, processing_time REAL,
        word_count INTEGER, created_at TEXT)'''

    def test_round_trip_and_update(self, result, tmp_path):
        history = TranscriptionHistory(tmp_path / 'h.db')
        record_id = history.add('a.wav', result['text'], result=result)
        assert history.get_result(record_id) == result
        assert history.get_recent()[0].has_timing

        set_segment_text(result['segments'][1], 'Até amanhã.')
        result['text'] = 'Olá. Até amanhã.'
        assert history.update(record_id, result)
        assert history.get_result(record_id)['segments'][1]['original_text'] == 'Até logo.'
        assert history.search('amanhã')[0].id == record_id

    def test_old_database_is_migrated_without_loss(self, tmp_path):
        path = tmp_path / 'velho.db'
        conn = sqlite3.connect(path)
        conn.execute(self.OLD_SCHEMA)
        conn.execute("INSERT INTO transcriptions (file_name, text, created_at) VALUES ('v.mp3', 'texto antigo', '2026-01-01')")
        conn.commit()
        conn.close()

        for _ in range(2):  # abrir de novo não pode repetir a migração
            history = TranscriptionHistory(path)
        record = history.get_recent()[0]
        assert (record.text, bool(record.has_timing)) == ('texto antigo', False)
        assert history.get_result(record.id) is None


class FakeGoogle:
    requests = []
    merge_lines = False

    def __init__(self, source, target):
        self.source, self.target = source, target

    def translate(self, text):
        FakeGoogle.requests.append((self.source, text))
        if self.merge_lines and '\n' in text:
            return 'linhas unidas'
        return text.upper()


class TestTranslation:
    @pytest.fixture
    def translator(self):
        FakeGoogle.requests, FakeGoogle.merge_lines = [], False
        translator = TranscriptionTranslator()
        translator.available, translator.translator = True, FakeGoogle
        return translator

    def test_keeps_times_in_one_request(self, translator, result):
        out = translator.translate_result(result, 'en')
        assert [(s['start'], s['text']) for s in out['segments']] == [
            (3.0, 'OLÁ, <B>MUNDO</B>.'), (61.16, 'ATÉ LOGO.')]
        assert out['segments'][0]['source_text'] == 'Olá, <b>mundo</b>.'
        assert 'words' not in out['segments'][0]
        assert out['text'] == 'OLÁ, <B>MUNDO</B>. ATÉ LOGO.'
        assert len(FakeGoogle.requests) == 1
        assert 'words' in result['segments'][0]  # o original não muda

    def test_falls_back_when_lines_do_not_match(self, translator, result):
        FakeGoogle.merge_lines = True
        out = translator.translate_result(result, 'en')
        assert [s['text'] for s in out['segments']] == ['OLÁ, <B>MUNDO</B>.', 'ATÉ LOGO.']

    def test_blank_sentence_keeps_alignment(self, translator, result):
        result['segments'][0]['text'] = ''
        out = translator.translate_result(result, 'en')
        assert [s['text'] for s in out['segments']] == ['', 'ATÉ LOGO.']
        assert len(FakeGoogle.requests) == 1

    def test_google_refusal_is_explained(self, translator, result, monkeypatch):
        class TooManyRequests(Exception):
            pass

        def refuse(*_):
            raise TooManyRequests()
        monkeypatch.setattr(FakeGoogle, 'translate', refuse)
        with pytest.raises(RuntimeError, match='excesso de acessos'):
            translator.translate_result(result, 'en')

    def test_whisper_chinese_code(self, translator, result):
        result['language'] = 'zh'
        translator.translate_result(result, 'en')
        assert FakeGoogle.requests[0][0] == 'zh-CN'

    def test_failure_is_reported(self, translator, result, monkeypatch):
        monkeypatch.setattr(FakeGoogle, 'translate', lambda *_: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            translator.translate_result(result, 'en')


@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='FFmpeg não instalado')
class TestVideoSubtitles:
    @pytest.fixture
    def make_video(self, tmp_path):
        def make(name):
            folder = tmp_path / "pasta d'água, teste"
            folder.mkdir(exist_ok=True)
            path = folder / name
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=c=navy:s=176x144:r=25:d=2',
                            '-f', 'lavfi', '-i', 'sine=d=2', '-shortest', str(path)], check=True)
            return path
        return make

    @staticmethod
    def streams(path):
        out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type', '-of', 'csv=p=0',
                              str(path)], capture_output=True, text=True, check=True).stdout
        return sorted(line.strip(', \r') for line in out.split())

    @pytest.mark.parametrize('name', ['v.mp4', 'v.mkv', 'v.webm', 'v.avi'])
    def test_as_track(self, make_video, result, name):
        from speech_scribe.core.subtitle_embedder import embed_subtitle_from_transcription
        outcome = embed_subtitle_from_transcription(str(make_video(name)), result, burn_in=False)
        assert outcome.success, outcome.error
        assert self.streams(outcome.output_path) == ['audio', 'subtitle', 'video']

    @pytest.mark.parametrize('name', ['v.wmv', 'v.mpg'])
    @pytest.mark.parametrize('burn_in', [True, False])
    def test_old_formats_become_mkv(self, make_video, result, name, burn_in):
        from speech_scribe.core.subtitle_embedder import embed_subtitle_from_transcription
        outcome = embed_subtitle_from_transcription(str(make_video(name)), result, burn_in=burn_in)
        assert outcome.success, outcome.error
        assert outcome.output_path.endswith('.mkv')
        assert self.streams(outcome.output_path) == ['audio', *([] if burn_in else ['subtitle']), 'video']

    def test_burned_with_apostrophe_and_nothing_overwritten(self, make_video, result):
        from speech_scribe.core.subtitle_embedder import embed_subtitle_from_transcription
        video = make_video('v.mp4')
        existing = video.with_suffix('.srt')
        existing.write_text('legenda do usuário', 'utf-8')
        messages = []
        outcome = embed_subtitle_from_transcription(str(video), result, progress_callback=messages.append)
        assert outcome.success, outcome.error
        assert self.streams(outcome.output_path) == ['audio', 'video']
        assert existing.read_text('utf-8') == 'legenda do usuário'
        assert outcome.srt_path.endswith('v (2).srt')
        assert messages
