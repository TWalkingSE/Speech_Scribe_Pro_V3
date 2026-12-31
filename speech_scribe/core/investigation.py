"""
🔎 Análise investigativa - Speech Scribe Pro V3

A IA não escreve tempos nem citações: ela aponta o número das frases. O tempo, o orador e
o trecho literal saem da própria transcrição, então uma citação nunca é inventada. O que
continua sendo escolha da IA (o que é relevante, a descrição) é avisado no relatório.
"""

import re
import unicodedata
from html import escape
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

from speech_scribe.core.exceptions import TranscriptionCancelled
from speech_scribe.core.exporters import DOCXExporter, is_doubtful, metadata_rows
from speech_scribe.core.timed_text import INAUDIBLE, UNKNOWN_SPEAKER, format_clock

# Na ordem em que aparecem no relatório
CATEGORIES = {
    'contradicoes': "⚠️ Possíveis contradições",
    'recusas': "❓ Recusas, “não sei” e “não lembro”",
    'pessoas': "👤 Pessoas citadas",
    'lugares': "📍 Lugares",
    'datas': "📅 Datas e horários",
    'valores': "💰 Valores e pagamentos",
    'contatos': "📞 Telefones, documentos e contas",
    'objetos': "🚗 Veículos, armas e objetos",
}
# Pedidas à IA. O item é algo dito no áudio e precisa aparecer na frase apontada
_LITERAL = ('pessoas', 'lugares', 'datas', 'valores', 'contatos', 'objetos')
# Nestas, o relatório traz todas as frases em que o item é dito, não só as que a IA apontou
_EVERY_MENTION = ('pessoas', 'lugares', 'contatos')
_QUOTES_SHOWN = 8  # por item; das demais frases, só o tempo

WARNING = (
    "Gerado por inteligência artificial no seu computador. Os tempos e os trechos entre aspas são "
    "copiados da transcrição; a seleção e as descrições são da IA, que pode errar ou deixar algo de "
    "fora, principalmente contradições sutis. Confira no áudio antes de usar."
)
NOT_FOUND = "o item não aparece nas frases apontadas"
DOUBTFUL = "trecho de baixa confiança na transcrição"
_CHECKED_AT_ONCE = 3  # falas comparadas por pedido
# Sem limite, a IA às vezes repete itens até acabar o espaço da resposta
_MAX_ITEMS, _MAX_REFERENCES, _MAX_PAIRS = 40, 12, 8


class AnswerTruncated(Exception):
    """A resposta não coube no espaço do modelo. O pedido deve ser dividido."""


Ask = Callable[[str, dict], Dict[str, Any]]


def _object(**properties) -> dict:
    return {'type': 'object', 'properties': properties, 'required': list(properties)}


def _list(items: dict, most: int) -> dict:
    return {'type': 'array', 'items': items, 'maxItems': most}


_TEXT, _NUMBER, _BOOLEAN = {'type': 'string'}, {'type': 'integer'}, {'type': 'boolean'}
# Contradições: um pedido só ora deixava passar, ora inventava. Aqui, dois modos de procurar que se
# completam (por tema e fala a fala) levantam suspeitas, e um terceiro pedido julga cada par isolado.
# Em áudio longo, a busca fala a fala levaria muito tempo: no lugar dela, a busca por tema é repetida
# sobre frases distantes que tratam do mesmo assunto ou citam o mesmo nome.
# A ordem dos campos importa: a IA escreve o que cada frase diz antes de julgar
_THEMES = {  # tema: categorias cujas frases tratam dele
    "onde cada pessoa estava, se saiu de lá, por onde passou e a que horas": ('lugares', 'datas'),
    "quem conhece quem, quem falou com quem, com quem a pessoa mora ou estava": ('pessoas',),
    "o que cada pessoa possui, usou, pagou, recebeu ou carregava": ('objetos', 'valores', 'contatos'),
    "o que cada pessoa fez, viu, ouviu ou sabia, quando, e quantas pessoas participaram": ('datas', 'pessoas'),
}
_SUSPICIONS = _object(pares=_list(_object(frase_a=_NUMBER, a_diz=_TEXT, frase_b=_NUMBER, b_diz=_TEXT), _MAX_PAIRS))
_CONFRONTATION = _object(verificacoes=_list(_object(
    frase=_NUMBER, afirma=_TEXT, mesmo_assunto=_list(_NUMBER, _MAX_REFERENCES), comparacao=_TEXT,
    incompativeis=_list(_NUMBER, _MAX_REFERENCES),
), _CHECKED_AT_ONCE))
# Um par por pedido: com vários, a IA às vezes explicava um par e respondia por outro
_JUDGMENT = _object(a=_TEXT, b=_TEXT, assunto=_TEXT, explicacao=_TEXT, contradicao=_BOOLEAN)


_FOUND = _object(item=_TEXT, detalhe=_TEXT, frases=_list(_NUMBER, _MAX_REFERENCES))
_EXTRACTION = _object(**{name: _list(_FOUND, _MAX_ITEMS) for name in _LITERAL})


def _extraction_prompt(lines: str) -> str:
    return f"""Você organiza a transcrição de um áudio para uma investigação. Cada linha é uma frase, com seu número.

TRANSCRIÇÃO:
{lines}

TAREFA: percorra a transcrição da primeira à última frase e liste TUDO o que houver em cada categoria, com um item separado para cada pessoa, lugar, data ou coisa. Em "item", o nome ou dado como foi falado; em "detalhe", o que se diz sobre ele.
- pessoas: pessoas citadas por nome, apelido ou parentesco. Não inclua quem está falando nem "senhor" e "senhora" como tratamento
- lugares: endereços, bairros, cidades, estabelecimentos
- datas: datas, dias e horários, com o acontecimento em "detalhe"
- valores: quantias e pagamentos
- contatos: telefones, e-mails, documentos, contas e chaves Pix
- objetos: veículos, placas, armas, celulares e outros objetos

REGRAS:
- Em "frases", ponha os números das frases que comprovam o item, exatamente como aparecem entre colchetes. Não cite esses números em "item" nem em "detalhe"
- Use SOMENTE o que está dito. Não complete, não deduza e não use conhecimento externo
- Não opine sobre culpa, mentira ou credibilidade de ninguém
- Lista vazia só quando não houver nada na categoria
- Escreva em português brasileiro, com detalhes curtos (até 20 palavras)
"""


def _theme_prompt(lines: str, theme: str) -> str:
    return f"""Você confere a transcrição de um áudio para uma investigação. Cada linha é uma frase, com seu número.

TRANSCRIÇÃO:
{lines}

TAREFA: procure versões diferentes sobre este tema: {theme}.
Liste pares de frases em que uma não combina com a outra: uma nega o que a outra admite, ou as duas contam o mesmo fato de outro jeito. Procure também entre frases distantes e no que é dito de passagem (um parente, um objeto ou um contato que não deveria existir segundo outra frase). Não use perguntas.
Em "a_diz" e "b_diz", o que cada frase afirma, em até 10 palavras. Lista vazia se não houver.
"""


def _confrontation_prompt(lines: str, checked: List[int]) -> str:
    return f"""Você confere a transcrição de um áudio para uma investigação. Cada linha é uma frase, com seu número.

TRANSCRIÇÃO:
{lines}

TAREFA: confira, uma a uma, as frases {', '.join(map(str, checked))}. Para cada uma:
- "afirma": o que ela afirma ou nega, em poucas palavras
- "mesmo_assunto": números das OUTRAS frases que tratam da mesma pessoa, lugar, objeto ou período, inclusive as distantes
- "comparacao": o que essas outras frases dizem e se podem ser verdade junto com ela, em até 30 palavras. Se alguém diz que ficou em um lugar por um período, veja se outra frase o põe fora dali nesse período
- "incompativeis": números das que NÃO podem ser verdade junto com ela. Vale quando alguém nega e depois admite, mesmo em parte. Lista vazia quando não houver

Uma pergunta não é incompatível com a resposta, nem uma fala que só acrescenta detalhes a outra.
Não opine sobre culpa, mentira ou credibilidade de ninguém. Escreva em português brasileiro.
"""


def _judgment_prompt(first: str, second: str) -> str:
    return f"""Você confere duas falas de um mesmo áudio, para uma investigação. Decida com rigor se elas se contradizem.

FALA A: {first}
FALA B: {second}

Responda:
- "a" e "b": o que cada fala afirma, entendida com aquilo a que ela responde, se houver
- "assunto": o assunto, em até 6 palavras
- "explicacao": as duas versões, na forma "Primeiro diz que...; depois diz que...", em até 30 palavras
- "contradicao": true se as duas não podem ser verdade ao mesmo tempo, se uma nega o que a outra admite, no todo ou em parte, ou se uma dá por certo algo que a outra exclui. false quando falam claramente de coisas, pessoas ou momentos diferentes, ou quando uma só acrescenta detalhe à outra

Não opine sobre culpa, mentira ou credibilidade de ninguém. Escreva em português brasileiro.
"""


# ================================
# Texto numerado
# ================================

def _numbered_lines(segments: List[dict]) -> List[Tuple[int, str]]:
    """(número, linha) de cada frase com conteúdo. O número é a posição em segments + 1."""
    has_speakers = any(s.get('speaker') for s in segments)
    lines = []
    for i, seg in enumerate(segments, 1):
        text = seg.get('text', '').strip()
        if text and text != INAUDIBLE:
            speaker = f"{seg.get('speaker') or UNKNOWN_SPEAKER}: " if has_speakers else ""
            lines.append((i, f"[{i}] {speaker}{text}"))
    return lines


def _pack(lines: List[Tuple[int, str]], max_chars: int) -> List[List[Tuple[int, str]]]:
    parts, size = [[]], 0
    for line in lines:
        if parts[-1] and size + len(line[1]) > max_chars:
            parts.append([])
            size = 0
        parts[-1].append(line)
        size += len(line[1]) + 1
    return parts


# ================================
# Conferência
# ================================

def _plain(text: str) -> str:
    text = unicodedata.normalize('NFD', text.lower())
    return ' '.join(re.findall(r'\w+', ''.join(c for c in text if not unicodedata.combining(c))))


def _compact(text: str) -> str:
    return _plain(text).replace(' ', '')


def _key(title: str) -> str:
    """'A minha irmã' e 'minha irmã' são o mesmo item"""
    return re.sub(r'^(?:(?:o|a|os|as|um|uma|meu|minha|seu|sua|no|na|do|da) )+(?=\w)', '', _plain(title))


def _is_mentioned(item: str, text: str) -> bool:
    """Todos os números e ao menos metade das palavras do item aparecem no texto."""
    words = _plain(item).split()
    present, compact = set(_plain(text).split()), _compact(text)
    if not all(w in compact for w in words if any(c.isdigit() for c in w)):
        return False
    relevant = [w for w in words if len(w) > 3 and not w.isdigit()] or words
    return sum(w in present or w.isdigit() for w in relevant) * 2 >= len(relevant)


def _valid_cpf(digits: str) -> bool:
    if len(digits) != 11 or len(set(digits)) == 1:
        return False
    for size in (9, 10):
        total = sum(int(d) * (size + 1 - i) for i, d in enumerate(digits[:size]))
        if (total * 10 % 11) % 10 != int(digits[size]):
            return False
    return True


# Dados com formato fixo são achados por regra, sem depender da IA
_IDENTIFIERS = (
    ('contatos', "E-mail", r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+'),
    ('contatos', "CNPJ", r'\b\d{2}\.?\d{3}\.?\d{3}/\d{4}-?\d{2}\b'),
    ('contatos', "CPF", r'\b\d{3}[. ]?\d{3}[. ]?\d{3}[- ]?\d{2}\b'),
    ('contatos', "Telefone", r'(?:\(\d{2}\)|\b\d{2})[ -]?9?[ .-]?\d{4}[ .-]?\d{4}\b|\b9?\d{4}-\d{4}\b'),
    ('objetos', "Placa", r'\b[A-Z]{3}[- ]?\d[A-Z\d]\d{2}\b'),
    ('valores', "", r'R\$ ?\d[\d.]*(?:,\d{2})?(?: (?:mil|milh(?:ão|ões)))?'
                    r'|\b\d[\d.]*(?:,\d{2})?(?: mil| milh(?:ão|ões) de)? reais\b'),
    # O Whisper às vezes separa os dígitos em outro lugar: 7999-812-3456
    ('contatos', "Número", r'(?<![\d.,])\d(?:[ .-]?\d){9,}(?!\d)'),
)


def find_identifiers(segments: List[dict]) -> List[Tuple[str, dict]]:
    """Telefones, documentos, e-mails, placas e quantias escritos na transcrição."""
    found = []
    for i, seg in enumerate(segments, 1):
        text = seg.get('text', '')
        for category, label, pattern in _IDENTIFIERS:
            for match in list(re.finditer(pattern, text)):
                value = match.group().strip(' .')
                if label == "CPF" and not _valid_cpf(re.sub(r'\D', '', value)):
                    continue
                found.append((category, {'item': f"{label} {value}".strip(), 'valor': value,
                                         'detalhe': "", 'frases': [i]}))
                # Já identificado: não pode ser lido de novo como outro tipo
                text = text[:match.start()] + ' ' * len(match.group()) + text[match.end():]
    return found


_REFUSAL = re.compile(
    r'\bnão (?:(?:quero|vou|posso|desejo|pretendo) (?:responder|falar|comentar|dizer)|tenho nada a (?:declarar|dizer)'
    r'|sei\b|(?:me )?(?:lembro|recordo)|(?:estou |tô )?(?:me )?(?:lembrando|lembrado|lembrada)|faço (?:a menor |nem )?ideia'
    r'|tenho (?:certeza|como (?:dizer|saber)))'
    r'|\bprefiro (?:não|ficar (?:em silêncio|calad[oa])|permanecer (?:em silêncio|calad[oa]))'
    r'|\b(?:vou|quero|desejo) (?:ficar|permanecer) (?:em silêncio|calad[oa])'
    r'|\bnada a declarar|\bsó (?:falo|respondo|vou falar|vou responder) (?:com|na presença)',
    re.IGNORECASE)


def find_refusals(segments: List[dict]) -> List[dict]:
    """Falas em que alguém se recusa a responder ou diz que não sabe ou não lembra, com a pergunta."""
    found = []
    for i, seg in enumerate(segments, 1):
        text = seg.get('text', '').strip()
        if text.endswith('?') or not _REFUSAL.search(text):
            continue
        question = segments[i - 2].get('text', '').strip() if i > 1 else ""
        if question.endswith('?'):
            found.append({'item': question, 'detalhe': "", 'frases': [i - 1, i]})
        else:
            found.append({'item': text, 'detalhe': "", 'frases': [i]})
    return found


# ================================
# Análise
# ================================

def investigate(segments: List[dict], ask: Ask, max_chars: int,
                is_cancelled: Callable[[], bool] = lambda: False,
                on_status: Callable[[str], None] = lambda message: None) -> Dict[str, Any]:
    """
    Levanta contradições, recusas, pessoas, lugares, datas, valores, contatos e objetos.

    Args:
        segments: Frases da transcrição, com tempo e orador
        ask: Envia (pedido, formato da resposta) à IA e devolve o JSON.
             Levanta AnswerTruncated quando a resposta não couber
        max_chars: Quanto texto cabe em cada pedido

    Returns:
        {'itens': {categoria: [item]}, 'notas': [...], 'frases': total}
    """
    lines = _numbered_lines(segments)
    if not lines:
        raise ValueError("a transcrição não tem frases com tempo. Transcreva o áudio de novo")

    notes: List[str] = []
    raw: Dict[str, List[dict]] = {name: [] for name in CATEGORIES}

    def extract(part):
        if is_cancelled():
            raise TranscriptionCancelled()
        try:
            answer = ask(_extraction_prompt('\n'.join(text for _, text in part)), _EXTRACTION)
            if len(part) > 1 and any(len(items or []) >= _MAX_ITEMS for items in answer.values()):
                raise AnswerTruncated()
        except AnswerTruncated:
            if len(part) > 1:
                half = len(part) // 2
                extract(part[:half])
                extract(part[half:])
            else:
                notes.append(f"A frase em {_clock(segments, part[0][0])} não pôde ser analisada.")
            return
        allowed = {n for n, _ in part}
        for name in _LITERAL:
            for item in answer.get(name) or []:
                raw[name].append({**item, 'frases': [n for n in item.get('frases', []) if n in allowed]})

    # Partes menores no levantamento: as listas de um trecho grande não caberiam na resposta
    parts = _pack(lines, max_chars // 2)
    for i, part in enumerate(parts, 1):
        on_status(f"Investigativa: levantando dados, parte {i} de {len(parts)}...")
        extract(part)

    raw['recusas'] = find_refusals(segments)
    raw['contradicoes'] = _contradictions(_pack(lines, max_chars), raw, segments, ask, max_chars, is_cancelled, on_status, notes)

    return {'itens': _resolve(raw, segments, notes), 'notas': notes, 'frases': len(lines)}


_NEGATION = re.compile(r'\b(?:não|nunca|jamais|nem|ninguém|nada|nenhum|nenhuma)\b', re.IGNORECASE)


def _clock(segments: List[dict], number: int) -> str:
    return format_clock(segments[number - 1]['start'])


def _contradictions(parts: List[List[Tuple[int, str]]], raw: Dict[str, List[dict]], segments: List[dict], ask: Ask,
                    max_chars: int, is_cancelled: Callable[[], bool], on_status: Callable[[str], None],
                    notes: List[str]) -> List[dict]:
    """Levanta pares suspeitos e devolve os que o julgamento confirma."""
    lines = [line for part in parts for line in part]
    pairs, unchecked = set(), set()

    def suspect(a, b, allowed):
        # Pergunta não afirma nada
        if a != b and {a, b} <= allowed and not any(segments[n - 1]['text'].strip().endswith('?') for n in (a, b)):
            pairs.add((min(a, b), max(a, b)))

    def scan(part, theme):
        if is_cancelled():
            raise TranscriptionCancelled()
        try:
            answer = ask(_theme_prompt('\n'.join(text for _, text in part), theme), _SUSPICIONS)
        except AnswerTruncated:
            unchecked.update(n for n, _ in part)
            return
        allowed = {n for n, _ in part}
        for pair in answer.get('pares') or []:
            suspect(pair.get('frase_a'), pair.get('frase_b'), allowed)

    def confront(numbers):
        if is_cancelled():
            raise TranscriptionCancelled()
        try:
            answer = ask(_confrontation_prompt('\n'.join(text for _, text in lines), numbers), _CONFRONTATION)
        except AnswerTruncated:
            if len(numbers) > 1:
                confront(numbers[:len(numbers) // 2])
                confront(numbers[len(numbers) // 2:])
            else:
                unchecked.update(numbers)
            return
        allowed = {n for n, _ in lines}
        for item in answer.get('verificacoes') or []:
            for other in item.get('incompativeis') or []:
                suspect(item.get('frase'), other, allowed)

    if len(lines) < 2:
        return []
    for i, part in enumerate(parts, 1):
        for k, theme in enumerate(_THEMES, 1):
            on_status(f"Investigativa: comparando versões, parte {i} de {len(parts)}, tema {k} de {len(_THEMES)}...")
            scan(part, theme)

    if len(parts) == 1:
        texts = {n: segments[n - 1]['text'].strip() for n, _ in lines}
        statements = [n for n, text in texts.items() if not text.endswith('?') and len(text.split()) >= 3]
        for i in range(0, len(statements), _CHECKED_AT_ONCE):
            on_status(f"Investigativa: comparando fala a fala, {i + 1} de {len(statements)}...")
            confront(statements[i:i + _CHECKED_AT_ONCE])
    else:
        searches = _distant(parts, raw, segments, max_chars)
        for i, (part, theme) in enumerate(searches, 1):
            on_status(f"Investigativa: comparando falas distantes, {i} de {len(searches)}...")
            scan(part, theme)
        notes.append("Áudio longo: contradições entre falas distantes foram procuradas nas que trazem os dados deste "
                     "relatório e nas negações. Uma dita sem citar nenhum deles pode ter ficado de fora.")
    if unchecked:
        notes.append("Falas que não puderam ser comparadas por completo: "
                     + ', '.join(_clock(segments, n) for n in sorted(unchecked)) + ".")
    return _judge(sorted(pairs), segments, ask, is_cancelled, on_status)


def _distant(parts: List[List[Tuple[int, str]]], raw: Dict[str, List[dict]], segments: List[dict],
             max_chars: int) -> List[Tuple[List[Tuple[int, str]], str]]:
    """(frases, tema) de cada busca entre partes diferentes: por assunto e por nome citado."""
    lines = [line for part in parts for line in part]
    part_of = {n: i for i, part in enumerate(parts) for n, _ in part}
    searches = []

    def search(numbers, theme):
        # Com as frases vizinhas: em "nunca falei com ele", o nome está na pergunta
        near = {m for n in numbers for m in (n - 1, n, n + 1)}
        for group in _pack([line for line in lines if line[0] in near], max_chars):
            if len({part_of[n] for n, _ in group}) > 1:
                searches.append((group, theme))

    negations = {n for n, _ in lines if _NEGATION.search(segments[n - 1]['text'])}
    for theme, categories in _THEMES.items():
        search(negations.union(*(item['frases'] for name in categories for item in raw[name])), theme)

    said = {n: f" {_plain(segments[n - 1]['text'])} " for n, _ in lines}
    names = {_key(item.get('item', '')): item['item'] for name in ('pessoas', 'lugares', 'objetos', 'contatos')
             for item in raw[name]}
    for key, name in names.items():
        mentions = {n for n, text in said.items() if key and f" {key} " in text}
        if len({part_of[n] for n in mentions}) > 1:
            search(mentions, f'tudo o que se diz sobre "{name}"')
    return searches


def _judge(pairs: List[Tuple[int, int]], segments: List[dict], ask: Ask, is_cancelled: Callable[[], bool],
           on_status: Callable[[str], None]) -> List[dict]:
    """
    Julga cada par só com as duas falas à vista. Sem resposta, a suspeita é mantida.

    Das frases em volta entra só aquela a que a fala responde: com mais contexto, a IA julgou pior nos testes.
    """

    def quoted(number):
        seg = segments[number - 1]
        before = segments[number - 2] if number > 1 else {'text': ""}
        text = before['text'].strip()
        # O Whisper às vezes escreve a pergunta sem "?". A troca de orador também mostra que é uma resposta
        answers = text.endswith('?') or (text and before.get('speaker') != seg.get('speaker'))
        speaker = f"{seg['speaker']}: " if seg.get('speaker') else ""
        return f'{speaker}"{seg["text"].strip()}"' + (f' (em resposta a: "{text}")' if answers else "")

    kept = []
    for i, (first, second) in enumerate(pairs, 1):
        if is_cancelled():
            raise TranscriptionCancelled()
        on_status(f"Investigativa: conferindo as suspeitas, {i} de {len(pairs)}...")
        try:
            verdict = ask(_judgment_prompt(quoted(first), quoted(second)), _JUDGMENT)
        except AnswerTruncated:
            verdict = {'contradicao': True, 'explicacao': "a IA não concluiu a conferência"}
        if verdict.get('contradicao'):
            kept.append({'item': verdict.get('assunto', '').strip() or "Versões a comparar",
                         'detalhe': verdict.get('explicacao', ''), 'frases': [first, second]})
    return kept


def _without_numbers(text: str, segments: List[dict], refs) -> str:
    """O número da frase só existe no pedido à IA. No relatório, ele vira o tempo da fala."""
    text = re.sub(r'\s*\((?:frases? )?\[?\d+\]?(?:(?:, ?| e | a )\[?\d+\]?)*\)',
                  lambda m: '' if 'frase' in m.group() or '[' in m.group() else m.group(), text)
    text = re.sub(r'\s*\((\d+)\)(?! ?\d)', lambda m: '' if int(m.group(1)) in refs else m.group(), text)
    if not re.search(r'\bfrases? \[?\d|\[\d', text, re.IGNORECASE):
        return text.strip()

    def clocks(match):
        return re.sub(r'\[?(\d+)\]?', lambda n: _clock(segments, int(n.group(1)))
                      if 0 < int(n.group(1)) <= len(segments) else n.group(), match.group())

    text = re.sub(r'\bfrases? \[?\d+\]?(?:(?:, | e | a | ou )\[?\d+\]?)*', clocks, text, flags=re.IGNORECASE)
    text = re.sub(r'\[\d+\]', clocks, text)
    # "a frase 18 nega, enquanto a 20 admite"
    text = re.sub(r'\b(a|as|na|da) (\d+)\b(?!:)', lambda m: f"{m.group(1)} de {_clock(segments, int(m.group(2)))}"
                  if int(m.group(2)) in refs else m.group(), text)
    return re.sub(r'\b([Ff])rase(s?) (?=\d+:)', lambda m: f"{m.group(1)}ala{m.group(2)} de ", text).strip()


def _resolve(raw: Dict[str, List[dict]], segments: List[dict], notes: List[str]) -> Dict[str, List[dict]]:
    """Confere as frases apontadas, junta repetidos e copia tempo, orador e trecho da transcrição."""
    speakers = {_key(s['speaker']) for s in segments if s.get('speaker')}
    said = [f" {_plain(s['text'])} " for s in segments]
    merged: Dict[str, Dict[str, dict]] = {name: {} for name in CATEGORIES}
    discarded = 0
    for name, items in raw.items():
        for item in items:
            refs = set(item['frases'])
            title, detail = (_without_numbers(item.get(k, ''), segments, refs) for k in ('item', 'detalhe'))
            found = True
            if name in _LITERAL:
                exact = {n for n in refs if _is_mentioned(title, segments[n - 1]['text'])}
                if name in _EVERY_MENTION and _key(title):
                    exact |= {i for i, text in enumerate(said, 1) if f" {_key(title)} " in text}
                if exact:  # as demais frases apontadas não dizem o item
                    refs = exact
                elif name == 'pessoas' and _key(title) in speakers:
                    continue  # é quem fala, não alguém citado
                else:  # número errado, ou item espalhado por várias frases
                    joined = ' '.join(segments[n - 1]['text'] for n in sorted(refs))
                    found = bool(refs) and _is_mentioned(title, joined)
                    if not found:
                        key = _compact(title)
                        elsewhere = {i for i, s in enumerate(segments, 1) if key and key in _compact(s['text'])}
                        if elsewhere:
                            refs, found = elsewhere, True
            if not title or not refs:
                discarded += 1
                continue
            entry = merged[name].setdefault(_key(title), {
                'item': title, 'detalhes': [], 'refs': set(), 'found': False,
            })
            entry['refs'] |= refs
            entry['found'] |= found
            detail = detail.rstrip('.')
            if detail and _plain(detail) not in map(_plain, entry['detalhes']):
                entry['detalhes'].append(detail)

    for name, item in find_identifiers(segments):
        value = _compact(item['valor'])
        same = next((e for group in ('contatos', 'valores', 'objetos') for e in merged[group].values()
                     if value in _compact(' '.join([e['item'], *e['detalhes']]))), None)
        if same is None:
            same = merged[name].setdefault(_key(item['item']), {
                'item': item['item'], 'detalhes': [], 'refs': set(), 'found': True,
            })
        same['refs'].update(item['frases'])
        same['found'] = True

    if discarded:
        notes.append(f"{discarded} item(ns) da IA descartado(s) por não apontar(em) uma frase válida.")

    result = {}
    for name in CATEGORIES:
        items = []
        for entry in merged[name].values():
            quoted = [segments[n - 1] for n in sorted(entry['refs'])]
            warnings = [] if entry['found'] else [NOT_FOUND]
            if any(is_doubtful(s) for s in quoted):
                warnings.append(DOUBTFUL)
            items.append({
                'item': entry['item'],
                'detalhe': '; '.join(entry['detalhes']),
                'trechos': [{'inicio': s['start'], 'fim': s['end'], 'orador': s.get('speaker', ''),
                             'texto': s['text'].strip()} for s in quoted],
                'avisos': warnings,
            })
        result[name] = sorted(items, key=lambda i: i['trechos'][0]['inicio'])
    return result


# ================================
# Relatório
# ================================

def _quote(excerpt: dict) -> str:
    speaker = f"{excerpt['orador']}: " if excerpt['orador'] else ""
    return f"{speaker}“{excerpt['texto']}”"


def _remarks(report: Dict[str, Any]) -> List[str]:
    model = [f"Modelo usado: {report['model_used']}."] if report.get('model_used') else []
    return model + report['notas']


def to_text(report: Dict[str, Any]) -> str:
    out = [WARNING, *_remarks(report), ""]
    for name, title in CATEGORIES.items():
        items = report['itens'].get(name, [])
        out.append(f"{title} ({len(items)})")
        for item in items:
            out.append(f"- {item['item']}" + (f": {item['detalhe']}" if item['detalhe'] else ""))
            shown, rest = item['trechos'][:_QUOTES_SHOWN], item['trechos'][_QUOTES_SHOWN:]
            out += [f"    [{format_clock(e['inicio'])}] {_quote(e)}" for e in shown]
            out += [f"    Também em: {', '.join(format_clock(e['inicio']) for e in rest)}"] if rest else []
            out += [f"    ATENÇÃO: {w}" for w in item['avisos']]
        if not items:
            out.append("- Nada encontrado")
        out.append("")
    return '\n'.join(out)


def to_html(report: Dict[str, Any]) -> str:
    """Cada tempo é um link 'ouvir:inicio:fim', que a janela usa para tocar o trecho."""
    out = [f"<p><i>{escape(WARNING)}</i></p>", *(f"<p>{escape(n)}</p>" for n in _remarks(report))]
    empty = []
    for name, title in CATEGORIES.items():
        items = report['itens'].get(name, [])
        if not items:
            empty.append(title)
            continue
        out.append(f"<h3>{title} ({len(items)})</h3>")
        for item in items:
            detail = f": {escape(item['detalhe'])}" if item['detalhe'] else ""
            # Cor fixa: a padrão, azul-escura, some no tema escuro
            links = [f'<a style="color:#3b8ee0" href="ouvir:{e["inicio"]}:{e["fim"]}">▶ {format_clock(e["inicio"])}</a>'
                     for e in item['trechos']]
            quotes = ''.join(f'<br>{link} {escape(_quote(e))}'
                             for link, e in list(zip(links, item['trechos']))[:_QUOTES_SHOWN])
            if len(links) > _QUOTES_SHOWN:
                quotes += f"<br>Também em: {', '.join(links[_QUOTES_SHOWN:])}"
            warnings = ''.join(f'<br><span style="color:#e67e22">Atenção: {w}</span>' for w in item['avisos'])
            out.append(f"<p><b>{escape(item['item'])}</b>{detail}{quotes}{warnings}</p>")
    if empty:
        out.append(f"<p>Nada encontrado em: {', '.join(empty)}.</p>")
    return ''.join(out)


def write_docx(report: Dict[str, Any], transcription: Dict[str, Any], path: Path):
    """Relatório no Word, com a identificação do arquivo e uma tabela por categoria."""
    from docx import Document

    doc = Document()
    doc.add_heading('Análise investigativa', 0)
    table = doc.add_table(rows=0, cols=2)
    for name, value in [*metadata_rows(transcription), ("Analisado por", report.get('model_used', ''))]:
        cells = table.add_row().cells
        cells[0].paragraphs[0].add_run(name).bold = True
        cells[1].text = value
    DOCXExporter.set_widths(table, [3.5, 12.5])
    doc.add_paragraph()
    doc.add_paragraph().add_run(WARNING).italic = True
    for note in report['notas']:
        doc.add_paragraph(note)

    for name, title in CATEGORIES.items():
        items = report['itens'].get(name, [])
        doc.add_heading(title.split(' ', 1)[1], level=1)  # sem o emoji
        if not items:
            doc.add_paragraph("Nada encontrado.")
            continue
        table = doc.add_table(rows=1, cols=2)
        table.style = 'Table Grid'
        for cell, header in zip(table.rows[0].cells, ("Item", "Onde foi dito")):
            cell.paragraphs[0].add_run(header).bold = True
        for item in items:
            cells = table.add_row().cells
            cells[0].paragraphs[0].add_run(item['item']).bold = True
            if item['detalhe']:
                cells[0].add_paragraph(item['detalhe'])
            for warning in item['avisos']:
                cells[0].add_paragraph().add_run(f"Atenção: {warning}").italic = True
            shown, rest = item['trechos'][:_QUOTES_SHOWN], item['trechos'][_QUOTES_SHOWN:]
            cells[1].text = '\n'.join(
                [f"[{format_clock(e['inicio'])}] {_quote(e)}" for e in shown]
                + ([f"Também em: {', '.join(format_clock(e['inicio']) for e in rest)}"] if rest else []))
        DOCXExporter.set_widths(table, [6.0, 10.0])
    doc.save(str(path))
