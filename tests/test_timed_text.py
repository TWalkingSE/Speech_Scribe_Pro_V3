"""Testes da temporização: frases, modos de apresentação, edição e legendas."""

import pytest

from speech_scribe.core import timed_text as tt
from speech_scribe.utils.subtitle_formats import build_cues, format_srt, format_timestamp_srt, format_timestamp_vtt


def words(text, start=0.0, step=0.5, speaker=None, probability=0.9):
    out = []
    for i, token in enumerate(text.split()):
        w = {'start': start + i * step, 'end': start + (i + 1) * step - 0.1,
             'word': ' ' + token, 'probability': probability}
        if speaker is not None:
            w['speaker'] = speaker
        out.append(w)
    return out


def segment(*word_lists, **extra):
    ws = [w for ws in word_lists for w in ws]
    return {'start': ws[0]['start'], 'end': ws[-1]['end'],
            'text': ''.join(w['word'] for w in ws).strip(), 'words': ws, **extra}


def texts(segments):
    return [s['text'] for s in segments]


class TestSplitSentences:
    def test_punctuation_inside_one_segment(self):
        out = tt.split_sentences([segment(words('Bom dia. Tudo bem? Sim!'))])
        assert texts(out) == ['Bom dia.', 'Tudo bem?', 'Sim!']
        assert out[1]['start'] == 1.0

    def test_sentence_across_segments(self):
        out = tt.split_sentences([segment(words('vamos começar')), segment(words('a reunião.', start=1.0))])
        assert texts(out) == ['vamos começar a reunião.']
        assert (out[0]['start'], out[0]['end']) == (0.0, 1.9)

    @pytest.mark.parametrize('text', ['O Dr. Silva chegou.', 'Sr. J. Souza falou.', 'A empresa S.A. fechou.'])
    def test_abbreviations_do_not_split(self, text):
        assert texts(tt.split_sentences([segment(words(text))])) == [text]

    def test_long_pause_splits(self):
        out = tt.split_sentences([segment(words('eu acho'), words('que não', start=5))])
        assert texts(out) == ['eu acho', 'que não']

    def test_speaker_change_splits(self):
        out = tt.split_sentences([segment(words('você vai', speaker='A'), words('vou sim', start=1, speaker='B'))])
        assert [(s['speaker'], s['text']) for s in out] == [('A', 'você vai'), ('B', 'vou sim')]

    def test_speech_without_punctuation_is_bounded(self):
        parts = [segment(words('fala ' * 10, start=i * 5)) for i in range(12)]
        out = tt.split_sentences(parts)
        assert len(out) > 1
        assert max(s['end'] - s['start'] for s in out) <= 41
        assert sum(len(s['text'].split()) for s in out) == 120

    def test_segments_without_words_are_kept(self):
        assert tt.split_sentences([{'start': 1, 'end': 2, 'text': ' oi '}]) == [{'start': 1, 'end': 2, 'text': 'oi'}]

    def test_low_confidence_and_repetition_flags(self):
        out = tt.split_sentences([segment(words('ruído estranho.', probability=0.3))])
        assert out[0]['confidence'] == 0.3
        assert tt.FLAG_LOW_CONFIDENCE in out[0]['flags']
        repeated = tt.split_sentences([segment(words('Obrigado. Obrigado. Obrigado. Fim.'))])
        assert [tt.FLAG_POSSIBLE_HALLUCINATION in s.get('flags', []) for s in repeated] == [True, True, True, False]


class TestModes:
    @pytest.fixture
    def segments(self):
        return tt.split_sentences([
            segment(words('Bom dia. Vamos começar.', start=3)),
            segment(words('Tenho uma dúvida.', start=31)),
        ])

    def test_sentence(self, segments):
        assert tt.render(segments, 'frase').splitlines()[0] == '[00:00:03 - 00:00:04] Bom dia.'

    def test_paragraph_groups_until_pause(self, segments):
        assert tt.render(segments, 'paragrafo') == (
            '[00:00:03]\nBom dia. Vamos começar.\n\n[00:00:31]\nTenho uma dúvida.')

    def test_interval(self, segments):
        assert tt.render(segments, 'intervalo', 30) == (
            '[00:00:00]\nBom dia. Vamos começar.\n\n[00:00:30]\nTenho uma dúvida.')

    def test_word(self, segments):
        assert tt.render(segments, 'palavra').splitlines()[:2] == ['00:00:03.000  Bom', '00:00:03.500  dia.']

    def test_plain_has_no_double_spaces(self, segments):
        assert tt.render(segments, 'corrido') == 'Bom dia. Vamos começar. Tenho uma dúvida.'

    def test_speakers_and_unknown(self, segments):
        segments[0]['speaker'] = segments[1]['speaker'] = 'Maria'
        lines = tt.render(segments, 'frase').splitlines()
        assert lines[0].endswith('] Maria: Bom dia.')
        assert lines[2].endswith('] Não identificado: Tenho uma dúvida.')

    def test_every_mode_keeps_every_word(self, segments):
        for mode in tt.TIMED_MODES:
            joined = ' '.join(b['text'] for b in tt.build_blocks(segments, mode))
            assert joined.split() == tt.plain_text(segments).split()

    def test_unknown_mode(self, segments):
        with pytest.raises(ValueError):
            tt.build_blocks(segments, 'xyz')

    def test_clock_rounding(self):
        assert tt.format_clock(3599.9996) == '01:00:00'
        assert tt.format_clock(1.16, millis=True) == '00:00:01.160'


class TestEditing:
    def test_edit_keeps_original_and_can_be_undone(self):
        s = {'start': 0, 'end': 1, 'text': 'oi mundo', 'words': words('oi mundo')}
        assert tt.set_segment_text(s, '  olá   mundo ')
        assert (s['text'], s['original_text']) == ('olá mundo', 'oi mundo')
        assert not tt.set_segment_text(s, 'olá mundo')
        assert tt.set_segment_text(s, 'oi mundo')
        assert not tt.is_edited(s)

    def test_edited_text_reaches_every_mode(self):
        s = tt.split_sentences([segment(words('Texto errado.'))])
        tt.set_segment_text(s[0], 'Texto certo.')
        for mode in (*tt.TIMED_MODES, 'corrido'):
            assert 'certo' in tt.render(s, mode) and 'errado' not in tt.render(s, mode)
        assert 'certo' in format_srt(build_cues(s))

    def test_blank_text_removes_from_output(self):
        s = tt.split_sentences([segment(words('Primeira. Segunda.'))])
        tt.set_segment_text(s[0], '')
        assert tt.render(s, 'frase') == '[00:00:00 - 00:00:01] Segunda.'

    def test_rename_speaker(self):
        s = tt.split_sentences([segment(words('Oi.', speaker='Orador 1'), words('Olá.', start=1, speaker='Orador 2'))])
        result = {'segments': s, 'speaker_segments': [{'speaker': 'Orador 1'}]}
        assert tt.rename_speaker(result, 'Orador 1', 'Ana') == 1
        assert s[0]['speaker'] == s[0]['words'][0]['speaker'] == result['speaker_segments'][0]['speaker'] == 'Ana'


class TestSubtitles:
    def test_timestamps_are_rounded_not_truncated(self):
        assert format_timestamp_srt(1.16) == '00:00:01,160'
        assert format_timestamp_srt(4.35) == '00:00:04,350'
        assert format_timestamp_vtt(59.9999) == '00:01:00.000'

    def test_long_sentence_is_split_and_readable(self):
        text = 'Esta frase bastante comprida precisa ser dividida em várias legendas, ' * 4
        cues = build_cues([segment(words(text, step=0.3))])
        assert len(cues) > 2
        for cue in cues:
            assert len(cue['text'].split('\n')) <= 2
            assert max(map(len, cue['text'].split('\n'))) <= 42
            assert cue['end'] - cue['start'] <= 7.01
        assert ' '.join(c['text'] for c in cues).split() == text.split()

    def test_short_cue_stays_longer_without_overlap(self):
        cues = build_cues([{'start': 0, 'end': 0.2, 'text': 'Oi.'}, {'start': 0.8, 'end': 1.0, 'text': 'Sim.'}])
        assert cues[0]['end'] == pytest.approx(0.76)
        assert cues[1]['end'] == pytest.approx(1.8)

    def test_adjacent_times_are_preserved(self):
        cues = build_cues([{'start': 0, 'end': 2.5, 'text': 'Um.'}, {'start': 2.5, 'end': 5, 'text': 'Dois.'}])
        assert cues[0]['end'] == 2.5


def test_labels_do_not_suggest_overlap():
    """Fins arredondados não podem passar do início da frase seguinte"""
    blocks = [{'start': 18.8, 'end': 21.6}, {'start': 21.9, 'end': 23.8}, {'start': 23.85, 'end': 23.95}]
    assert tt.time_labels(blocks, 'frase') == [
        '00:00:18 - 00:00:21', '00:00:21 - 00:00:23', '00:00:23 - 00:00:24']
