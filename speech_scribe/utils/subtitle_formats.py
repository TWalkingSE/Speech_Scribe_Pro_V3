"""
Formatação de legendas compartilhada entre CLI, GUI e exportadores.
"""

from typing import List

MAX_LINE_CHARS = 42
MAX_LINES = 2
MIN_CUE_SECONDS = 1.0
MAX_CUE_SECONDS = 7.0
MAX_CHARS_PER_SECOND = 17
_CUE_GAP = 0.04


def _timestamp(seconds: float, separator: str) -> str:
    # Arredonda em milissegundos inteiros: truncar float faz 1.16 virar 1,159
    total_ms = max(0, round(seconds * 1000))
    total, millis = divmod(total_ms, 1000)
    return f"{total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d}{separator}{millis:03d}"


def format_timestamp_srt(seconds: float) -> str:
    """Formata timestamp para SRT (HH:MM:SS,mmm)."""
    return _timestamp(seconds, ',')


def format_timestamp_vtt(seconds: float) -> str:
    """Formata timestamp para VTT (HH:MM:SS.mmm)."""
    return _timestamp(seconds, '.')


def format_srt(segments: List[dict]) -> str:
    """Formata segmentos em formato SRT."""
    lines = []
    for i, seg in enumerate(segments, 1):
        start = format_timestamp_srt(seg.get('start', 0))
        end = format_timestamp_srt(seg.get('end', 0))
        lines += [str(i), f"{start} --> {end}", seg.get('text', '').strip(), ""]
    return "\n".join(lines)


def format_vtt(segments: List[dict], header: List[str] = None, cue_ids: bool = False) -> str:
    """Formata segmentos em formato VTT."""
    lines = ["WEBVTT", ""]
    if header:
        lines += [*header, ""]
    for i, seg in enumerate(segments, 1):
        start = format_timestamp_vtt(seg.get('start', 0))
        end = format_timestamp_vtt(seg.get('end', 0))
        if cue_ids:
            lines.append(f"cue-{i}")
        lines += [f"{start} --> {end}", seg.get('text', '').strip(), ""]
    return "\n".join(lines)


# ================================
# Divisão em legendas legíveis
# ================================

def _fits(text: str) -> bool:
    return len(_wrap(text)) <= MAX_LINES


def _wrap(text: str) -> List[str]:
    """Quebra em linhas de até 42 caracteres, equilibradas quando couber em duas."""
    if len(text) <= MAX_LINE_CHARS:
        return [text]

    words = text.split()
    best = None
    for i in range(1, len(words)):
        first, second = ' '.join(words[:i]), ' '.join(words[i:])
        if len(first) <= MAX_LINE_CHARS and len(second) <= MAX_LINE_CHARS:
            balance = abs(len(first) - len(second))
            if best is None or balance < best[0]:
                best = (balance, [first, second])
    if best:
        return best[1]

    lines, current = [], ''
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and len(candidate) > MAX_LINE_CHARS:
            lines.append(current)
            current = word
        else:
            current = candidate
    return [*lines, current] if current else lines


def _tokens(segment: dict) -> List[dict]:
    """Palavras com tempo. Sem elas, distribui a duração pelo tamanho do texto."""
    words = segment.get('words')
    if words and 'original_text' not in segment:
        return [{'start': w['start'], 'end': w['end'], 'text': w['word']} for w in words]

    pieces = segment.get('text', '').split()
    start = segment.get('start', 0)
    duration = max(0.0, segment.get('end', start) - start)
    total = sum(len(p) + 1 for p in pieces) or 1
    tokens, position = [], 0
    for piece in pieces:
        begin = start + duration * position / total
        position += len(piece) + 1
        tokens.append({'start': begin, 'end': start + duration * position / total, 'text': ' ' + piece})
    return tokens


def build_cues(segments: List[dict]) -> List[dict]:
    """
    Divide as frases em legendas de até 2 linhas de 42 caracteres e 7 segundos.

    Legendas curtas demais para ler ficam mais tempo na tela, sem invadir a próxima.
    """
    cues: List[dict] = []

    for segment in segments:
        if not segment.get('text', '').strip():
            continue
        current: List[dict] = []

        def flush():
            if current:
                text = ''.join(t['text'] for t in current).strip()
                if text:
                    cues.append({'start': current[0]['start'], 'end': current[-1]['end'], 'text': text})
                current.clear()

        for token in _tokens(segment):
            if current:
                text = ''.join(t['text'] for t in current) + token['text']
                too_long = token['end'] - current[0]['start'] > MAX_CUE_SECONDS
                # Aproveita a vírgula para não cortar a ideia no meio
                at_comma = (
                    current[-1]['text'].rstrip()[-1:] in ',;:'
                    and len(text) > MAX_LINE_CHARS * MAX_LINES * 0.6
                )
                if too_long or at_comma or not _fits(text.strip()):
                    flush()
            current.append(token)
        flush()

    for i, cue in enumerate(cues):
        needed = max(MIN_CUE_SECONDS, len(cue['text']) / MAX_CHARS_PER_SECOND)
        end = max(cue['end'], cue['start'] + min(needed, MAX_CUE_SECONDS))
        if i + 1 < len(cues):
            next_start = cues[i + 1]['start']
            end = min(end, max(next_start - _CUE_GAP, min(cue['end'], next_start)))
        cue['end'] = end
        cue['text'] = '\n'.join(_wrap(cue['text']))
    return cues
