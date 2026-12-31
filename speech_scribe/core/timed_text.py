#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
⏱️ Texto com temporização - Speech Scribe Pro V3
Monta frases a partir das palavras do Whisper e as apresenta em diferentes modos.

Cada segmento é um dict com 'start', 'end', 'text' e, quando houver, 'speaker',
'words', 'confidence', 'flags', 'original_text' e 'reviewed'.
"""

from typing import Any, Dict, List, Optional

MODE_SENTENCE = "frase"
MODE_PARAGRAPH = "paragrafo"
MODE_INTERVAL = "intervalo"
MODE_WORD = "palavra"
MODE_PLAIN = "corrido"
TIMED_MODES = (MODE_SENTENCE, MODE_PARAGRAPH, MODE_INTERVAL, MODE_WORD)

UNKNOWN_SPEAKER = "Não identificado"
INAUDIBLE = "[inaudível]"

FLAG_LOW_CONFIDENCE = "baixa_confianca"
FLAG_POSSIBLE_HALLUCINATION = "possivel_alucinacao"

LOW_CONFIDENCE = 0.6
LOW_WORD_CONFIDENCE = 0.5

DEFAULT_INTERVAL = 30

SENTENCE_PAUSE = 1.5
_PARAGRAPH_PAUSE = 2.0
_PARAGRAPH_MAX = 60.0
_SOFT_MAX = 20.0  # a partir daqui, uma vírgula já encerra a frase
_HARD_MAX = 40.0
_SEGMENT_BREAK_MIN = 8.0  # fala sem pontuação: usa a divisão do Whisper

_ABBREVIATIONS = {
    "sr.", "sra.", "srs.", "dr.", "dra.", "drs.", "prof.", "profa.", "art.", "arts.",
    "inc.", "av.", "r.", "n.", "nº.", "no.", "pág.", "p.", "ex.", "exmo.", "exma.",
    "del.", "cel.", "cap.", "sgt.", "ten.", "maj.", "gen.", "mr.", "mrs.", "ms.", "st.",
}


# ================================
# Construção das frases
# ================================

def ends_sentence(word: str) -> bool:
    """A palavra traz pontuação final de verdade, e não de abreviatura ou sigla"""
    token = word.strip().strip('"\'”’»)]')
    if not token or token[-1] not in ".?!…":
        return False
    if token.endswith("."):
        if token.lower() in _ABBREVIATIONS:
            return False
        # Iniciais ("J.") e siglas ("S.A.") não encerram a frase
        if len(token) == 2 and token[0].isupper():
            return False
        if token.count(".") > 1 and not token.endswith(".."):
            return False
    return True


def _make_sentence(words: List[dict], sources: List[dict]) -> Dict[str, Any]:
    sentence: Dict[str, Any] = {
        'start': words[0]['start'],
        'end': max(words[-1]['end'], words[0]['start']),
        'text': ''.join(w['word'] for w in words).strip(),
        'words': words,
    }
    speaker = words[0].get('speaker')
    if speaker:
        sentence['speaker'] = speaker

    probabilities = [w['probability'] for w in words if w.get('probability') is not None]
    if probabilities:
        sentence['confidence'] = round(sum(probabilities) / len(probabilities), 3)

    flags = {flag for source in sources for flag in source.get('flags', [])}
    if sentence.get('confidence', 1.0) < LOW_CONFIDENCE:
        flags.add(FLAG_LOW_CONFIDENCE)
    if flags:
        sentence['flags'] = sorted(flags)
    return sentence


def split_sentences(segments: List[dict]) -> List[dict]:
    """
    Remonta as frases usando o tempo de cada palavra.

    Quebra na pontuação final, em pausas longas e na troca de orador. Segmentos
    sem tempo por palavra são mantidos como vieram.
    """
    sentences: List[dict] = []
    words: List[dict] = []
    sources: List[dict] = []

    def flush():
        nonlocal words, sources
        if words:
            sentence = _make_sentence(words, sources)
            if sentence['text']:
                sentences.append(sentence)
        words, sources = [], []

    for segment in segments:
        segment_words = segment.get('words') or []
        if not segment_words:
            flush()
            if segment.get('text', '').strip():
                sentences.append({**segment, 'text': segment['text'].strip()})
            continue

        if words and words[-1]['end'] - words[0]['start'] >= _SEGMENT_BREAK_MIN:
            flush()

        for word in segment_words:
            if words:
                previous = words[-1]
                length = previous['end'] - words[0]['start']
                if (
                    ends_sentence(previous['word'])
                    or word['start'] - previous['end'] > SENTENCE_PAUSE
                    or word.get('speaker') != previous.get('speaker')
                    or (length > _SOFT_MAX and previous['word'].strip()[-1:] in ",;:")
                    or length > _HARD_MAX
                ):
                    flush()
            words.append(word)
            if not sources or sources[-1] is not segment:
                sources.append(segment)

    flush()
    _flag_repetitions(sentences)
    return sentences


def _flag_repetitions(sentences: List[dict]):
    """Três ou mais frases idênticas em sequência são um sinal comum de texto inventado."""
    run_start = 0
    for i in range(1, len(sentences) + 1):
        same = (
            i < len(sentences)
            and sentences[i]['text'].lower() == sentences[run_start]['text'].lower()
        )
        if same:
            continue
        if i - run_start >= 3:
            for sentence in sentences[run_start:i]:
                flags = set(sentence.get('flags', []))
                flags.add(FLAG_POSSIBLE_HALLUCINATION)
                sentence['flags'] = sorted(flags)
        run_start = i


# ================================
# Leitura e edição
# ================================

def visible_segments(segments: List[dict]) -> List[dict]:
    """Segmentos com texto. Apagar o texto de uma frase a retira da saída."""
    return [s for s in segments if s.get('text', '').strip()]


def plain_text(segments: List[dict]) -> str:
    """Texto corrido, sem espaços duplicados."""
    return ' '.join(s['text'].strip() for s in visible_segments(segments))


def set_segment_text(segment: dict, text: str) -> bool:
    """Altera o texto preservando o original da máquina. Retorna True se mudou."""
    text = ' '.join(text.split())
    if text == segment.get('text', ''):
        return False
    original = segment.setdefault('original_text', segment.get('text', ''))
    segment['text'] = text
    if text == original:
        del segment['original_text']
    return True


def is_edited(segment: dict) -> bool:
    return 'original_text' in segment


def rename_speaker(result: Dict[str, Any], old: str, new: str) -> int:
    """Renomeia um orador em toda a transcrição. Retorna quantas frases mudaram."""
    changed = 0
    for segment in result.get('segments', []):
        if segment.get('speaker', '') == old:
            segment['speaker'] = new
            changed += 1
        for word in segment.get('words') or []:
            if word.get('speaker', '') == old:
                word['speaker'] = new
    for turn in result.get('speaker_segments') or []:
        if turn.get('speaker') == old:
            turn['speaker'] = new
    return changed


def low_confidence_words(segment: dict) -> List[str]:
    """Palavras em que o modelo teve dúvida. Vazio se a frase já foi corrigida."""
    if is_edited(segment):
        return []
    return [
        w['word'].strip() for w in segment.get('words') or []
        if w.get('probability') is not None and w['probability'] < LOW_WORD_CONFIDENCE
    ]


# ================================
# Modos de apresentação
# ================================

def _block(start: float, end: float, text: str, speaker: str, segments: List[int]) -> dict:
    return {'start': start, 'end': end, 'text': text, 'speaker': speaker, 'segments': segments}


def _timed_words(segment: dict) -> Optional[List[dict]]:
    """Palavras com tempo, ou None quando o texto foi alterado e elas não valem mais."""
    if is_edited(segment):
        return None
    return segment.get('words') or None


def _paragraph_blocks(segments: List[dict], indexes: List[int]) -> List[dict]:
    blocks: List[dict] = []
    for i in indexes:
        seg = segments[i]
        speaker = seg.get('speaker', '')
        last = blocks[-1] if blocks else None
        if (
            last
            and last['speaker'] == speaker
            and seg['start'] - last['end'] < _PARAGRAPH_PAUSE
            and seg['end'] - last['start'] <= _PARAGRAPH_MAX
        ):
            last['text'] += ' ' + seg['text'].strip()
            last['end'] = seg['end']
            last['segments'].append(i)
        else:
            blocks.append(_block(seg['start'], seg['end'], seg['text'].strip(), speaker, [i]))
    return blocks


def _interval_blocks(segments: List[dict], indexes: List[int], interval: float) -> List[dict]:
    blocks: List[dict] = []
    has_speakers = any(segments[i].get('speaker') for i in indexes)
    last_speaker = None

    for i in indexes:
        seg = segments[i]
        speaker = seg.get('speaker', '')
        words = _timed_words(seg)
        pieces = (
            [(w['start'], w['end'], w['word']) for w in words] if words
            else [(seg['start'], seg['end'], ' ' + seg['text'].strip())]
        )
        for start, end, text in pieces:
            mark = int(start // interval) * interval
            if not blocks or blocks[-1]['start'] != mark:
                blocks.append(_block(mark, end, '', '', []))
                last_speaker = None
            block = blocks[-1]
            if has_speakers and speaker != last_speaker:
                separator = '\n' if block['text'] else ''
                block['text'] += f"{separator}{speaker or UNKNOWN_SPEAKER}:"
                last_speaker = speaker
            block['text'] += text
            block['end'] = max(block['end'], end)
            if i not in block['segments']:
                block['segments'].append(i)

    for block in blocks:
        block['text'] = block['text'].strip()
    return blocks


def build_blocks(segments: List[dict], mode: str = MODE_SENTENCE,
                 interval: float = DEFAULT_INTERVAL) -> List[dict]:
    """
    Agrupa os segmentos conforme o modo.

    Cada bloco traz em 'segments' os índices de origem na lista recebida.
    """
    indexes = [i for i, s in enumerate(segments) if s.get('text', '').strip()]

    if mode == MODE_SENTENCE:
        return [
            _block(s['start'], s['end'], s['text'].strip(), s.get('speaker', ''), [i])
            for i, s in ((i, segments[i]) for i in indexes)
        ]
    if mode == MODE_PARAGRAPH:
        return _paragraph_blocks(segments, indexes)
    if mode == MODE_INTERVAL:
        return _interval_blocks(segments, indexes, max(1, interval))
    if mode == MODE_WORD:
        blocks = []
        for i in indexes:
            seg = segments[i]
            speaker = seg.get('speaker', '')
            words = _timed_words(seg)
            if words:
                blocks.extend(
                    _block(w['start'], w['end'], w['word'].strip(), w.get('speaker', speaker), [i])
                    for w in words if w['word'].strip()
                )
            else:
                blocks.append(_block(seg['start'], seg['end'], seg['text'].strip(), speaker, [i]))
        return blocks
    raise ValueError(f"Modo de temporização desconhecido: {mode}")


# ================================
# Formatação
# ================================

def format_clock(seconds: float, millis: bool = False) -> str:
    """HH:MM:SS, com milissegundos opcionais. Arredonda antes de separar as partes."""
    total_ms = max(0, round(seconds * 1000))
    total, ms = divmod(total_ms, 1000)
    clock = f"{total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d}"
    return f"{clock}.{ms:03d}" if millis else clock


def time_labels(blocks: List[dict], mode: str) -> List[str]:
    """
    Rótulos de tempo dos blocos, iguais na tela e nos arquivos.

    O início arredonda para baixo: voltar ao tempo indicado nunca corta a fala. O fim
    arredonda para o segundo mais próximo e é limitado ao início seguinte, para não sugerir vozes
    simultâneas que não existem.
    """
    if mode == MODE_WORD:
        return [format_clock(b['start'], millis=True) for b in blocks]
    starts = [int(b['start']) for b in blocks]
    if mode != MODE_SENTENCE:
        return [format_clock(start) for start in starts]
    labels = []
    for i, start in enumerate(starts):
        end = round(blocks[i]['end'])
        if i + 1 < len(starts):
            end = min(end, starts[i + 1])
        labels.append(f"{format_clock(start)} - {format_clock(max(end, start + 1))}")
    return labels


def render_blocks(blocks: List[dict], mode: str) -> str:
    """Texto final com os tempos, pronto para copiar ou salvar."""
    labels = time_labels(blocks, mode)
    if mode == MODE_WORD:
        return '\n'.join(f"{label}  {b['text']}" for label, b in zip(labels, blocks))

    has_speakers = any(b['speaker'] for b in blocks)
    if mode == MODE_SENTENCE:
        lines = []
        for label, b in zip(labels, blocks):
            speaker = f"{b['speaker'] or UNKNOWN_SPEAKER}: " if has_speakers else ""
            lines.append(f"[{label}] {speaker}{b['text']}")
        return '\n'.join(lines)

    parts = []
    for label, b in zip(labels, blocks):
        header = f"[{label}]"
        if mode == MODE_PARAGRAPH and has_speakers:
            header += f" {b['speaker'] or UNKNOWN_SPEAKER}"
        parts.append(f"{header}\n{b['text']}")
    return '\n\n'.join(parts)


def render(segments: List[dict], mode: str = MODE_SENTENCE,
           interval: float = DEFAULT_INTERVAL) -> str:
    """Atalho: agrupa e formata. O modo 'corrido' devolve só o texto."""
    if mode == MODE_PLAIN:
        return plain_text(segments)
    return render_blocks(build_blocks(segments, mode, interval), mode)
