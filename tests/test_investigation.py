"""Testes da análise investigativa (core/investigation.py), com a IA simulada"""

import json

import pytest

from speech_scribe.core import investigation as inv
from speech_scribe.core.exceptions import TranscriptionCancelled


def make_segments(*texts, speakers=None):
    return [{'start': i * 10.0, 'end': i * 10.0 + 5, 'text': t, 'words': [],
             **({'speaker': speakers[i]} if speakers else {})} for i, t in enumerate(texts)]


class FakeAI:
    """
    Responde a cada tipo de pedido.

    conflicts: {frase: [incompatíveis]}, achadas na conferência fala a fala
    pairs: [(a, b)], achados na varredura por tema
    rejected: textos cujos pares o julgamento recusa
    """

    def __init__(self, conflicts=None, pairs=(), rejected=(), **items):
        self.items, self.conflicts, self.pairs, self.rejected = items, conflicts or {}, pairs, rejected
        self.prompts = {'extracao': [], 'tema': [], 'fala': [], 'julgamento': []}

    def __call__(self, prompt, schema):
        if schema is inv._EXTRACTION:
            self.prompts['extracao'].append(prompt)
            return {name: self.items.get(name, []) for name in schema['properties']}
        if schema is inv._SUSPICIONS:
            self.prompts['tema'].append(prompt)
            return {'pares': [{'frase_a': a, 'a_diz': "", 'frase_b': b, 'b_diz': ""} for a, b in self.pairs]}
        if schema is inv._CONFRONTATION:
            self.prompts['fala'].append(prompt)
            checked = prompt.split('as frases ')[1].split('. Para cada')[0]
            return {'verificacoes': [{'frase': n, 'incompativeis': self.conflicts.get(n, [])}
                                     for n in map(int, checked.split(', '))]}
        self.prompts['julgamento'].append(prompt)
        return {'assunto': f"Assunto {len(self.prompts['julgamento'])}",
                'explicacao': "Primeiro diz uma coisa; depois diz outra",
                'contradicao': not any(text in prompt for text in self.rejected)}


def run(segments, ai, max_chars=10000, **kwargs):
    return inv.investigate(segments, ai, max_chars, **kwargs)


def item(name, *refs, detail=""):
    return {'item': name, 'detalhe': detail, 'frases': list(refs)}


# ---------- Conferência ----------

def test_time_speaker_and_quote_come_from_the_transcript():
    segments = make_segments("Quem estava lá?", "O meu cunhado Marcos.", speakers=["Delegada", "Daniel"])
    report = run(segments, FakeAI(pessoas=[item("Marcos", 2, detail="cunhado")]))

    person = report['itens']['pessoas'][0]
    assert person['detalhe'] == "cunhado"
    assert person['trechos'] == [{'inicio': 10.0, 'fim': 15.0, 'orador': "Daniel", 'texto': "O meu cunhado Marcos."}]
    assert person['avisos'] == []


def test_wrong_reference_is_corrected_by_searching_the_transcript():
    segments = make_segments("Bom dia a todos.", "Falei com o Marcos.", "Depois fui embora.")
    report = run(segments, FakeAI(pessoas=[item("Marcos", 3)]))
    assert [e['inicio'] for e in report['itens']['pessoas'][0]['trechos']] == [10.0]


def test_item_never_said_is_flagged():
    report = run(make_segments("Falei com ele ontem."), FakeAI(pessoas=[item("Roberto Carlos", 1)]))
    assert report['itens']['pessoas'][0]['avisos'] == [inv.NOT_FOUND]


def test_item_without_a_valid_sentence_is_discarded_and_reported():
    report = run(make_segments("Falei com ele ontem."), FakeAI(objetos=[item("Moto", 0, 99)]))
    assert report['itens']['objetos'] == []
    assert any("1 item(ns)" in n for n in report['notas'])


def test_doubtful_sentence_is_flagged():
    segments = make_segments("Falei com o Marcos.")
    segments[0]['flags'] = ['baixa_confianca']
    segments[0]['confidence'] = 0.2
    report = run(segments, FakeAI(pessoas=[item("Marcos", 1)]))
    assert inv.DOUBTFUL in report['itens']['pessoas'][0]['avisos']


def test_repeated_items_are_merged():
    segments = make_segments("A minha irmã Carla estava.", "Carla saiu cedo.")
    report = run(segments, FakeAI(pessoas=[item("A Carla", 1, detail="irmã"), item("Carla", 2, detail="saiu cedo")]))
    assert len(report['itens']['pessoas']) == 1
    assert report['itens']['pessoas'][0]['detalhe'] == "irmã; saiu cedo"
    assert len(report['itens']['pessoas'][0]['trechos']) == 2


def test_sentence_numbers_become_times_in_descriptions():
    segments = make_segments(*[f"Frase qualquer {i}" for i in range(1, 8)])
    clean = lambda text, refs: inv._without_numbers(text, segments, refs)  # noqa: E731
    assert clean("A frase 2 nega, enquanto a 4 admite", {2, 4}) == "A fala de 00:00:10 nega, enquanto a de 00:00:30 admite"
    assert clean("Frases 2 e 4 divergem", {2, 4}) == "Falas de 00:00:10 e 00:00:30 divergem"
    assert clean("Ouvido por Rita (frases 4, 5)", {4, 5}) == "Ouvido por Rita"
    assert clean("Não sabe dizer (4)", {4}) == "Não sabe dizer"
    assert clean("Telefone (79) 99812-3456, às 20h", {4}) == "Telefone (79) 99812-3456, às 20h"


def test_every_mention_of_a_person_is_listed_and_unrelated_sentences_are_dropped():
    segments = make_segments("Falei com o Beto.", "Ele estava bem.", "O Beto saiu.", "A Betoneira quebrou.")
    report = run(segments, FakeAI(pessoas=[item("Beto", 1, 2)]))
    assert [e['inicio'] for e in report['itens']['pessoas'][0]['trechos']] == [0.0, 20.0]


def test_who_is_speaking_is_not_a_person_mentioned():
    segments = make_segments("Bom dia.", "Falei com o Daniel ontem.", speakers=["Delegada", "Daniel"])
    report = run(segments, FakeAI(pessoas=[item("Delegada", 1), item("Daniel", 2)]))
    assert [i['item'] for i in report['itens']['pessoas']] == ["Daniel"]


# ---------- Recusas ----------

@pytest.mark.parametrize("answer", [
    "Prefiro não responder sobre isso.", "Não sei dizer.", "Eu não me lembro direito.", "Não lembro, faz tempo.",
    "Vou ficar em silêncio.", "Só falo com meu advogado.", "Não tenho certeza.", "Nada a declarar.",
    "Não faço ideia.", "Não quero falar disso.",
])
def test_refusal_is_found_without_the_ai(answer):
    report = run(make_segments("De quem é a arma?", answer), FakeAI())
    refusal = report['itens']['recusas']
    assert len(refusal) == 1 and refusal[0]['item'] == "De quem é a arma?"
    assert [e['texto'] for e in refusal[0]['trechos']] == ["De quem é a arma?", answer]


@pytest.mark.parametrize("text", [
    "Não, o meu carro é um Gol preto.", "O senhor tem o direito de permanecer em silêncio.",
    "O senhor não lembra de mais nada?", "Não estive lá.", "Eu sei quem foi.",
])
def test_ordinary_sentence_is_not_a_refusal(text):
    assert inv.find_refusals(make_segments("Pergunta?", text)) == []


# ---------- Dados de formato fixo ----------

@pytest.mark.parametrize("text, category, expected", [
    ("Meu CPF é 529.982.247-25.", 'contatos', "CPF 529.982.247-25"),
    ("O CNPJ é 11.222.333/0001-81.", 'contatos', "CNPJ 11.222.333/0001-81"),
    ("Liga no 79 99812-3456.", 'contatos', "Telefone 79 99812-3456"),
    ("Liga no (79) 3211-4567.", 'contatos', "Telefone (79) 3211-4567"),
    ("O número é 7999-812-3456.", 'contatos', "Número 7999-812-3456"),
    ("Escreve para rita.souza@exemplo.com.", 'contatos', "E-mail rita.souza@exemplo.com"),
    ("A placa é QKZ4B27.", 'objetos', "Placa QKZ4B27"),
    ("A placa é ABC-1234.", 'objetos', "Placa ABC-1234"),
    ("Paguei R$ 1.250,00 a ele.", 'valores', "R$ 1.250,00"),
    ("Foram 1.200 reais.", 'valores', "1.200 reais"),
    ("Foram 30 mil reais.", 'valores', "30 mil reais"),
])
def test_fixed_format_data_is_found_without_the_ai(text, category, expected):
    report = run(make_segments(text), FakeAI())
    assert [i['item'] for i in report['itens'][category]] == [expected]
    assert sum(len(items) for items in report['itens'].values()) == 1


def test_invalid_cpf_is_not_called_cpf():
    found = inv.find_identifiers(make_segments("O número é 529.982.247-26."))
    assert not any(i['item'].startswith("CPF") for _, i in found)


def test_data_already_listed_by_the_ai_is_not_repeated():
    segments = make_segments("Fiz um Pix para 79 99812-3456.", "Meu e-mail é rita@exemplo.com.")
    report = run(segments, FakeAI(contatos=[item("79 99812-3456", 1), item("E-mail de Rita", 2, detail="rita@exemplo.com")]))
    assert [i['item'] for i in report['itens']['contatos']] == ["79 99812-3456", "E-mail de Rita"]


# ---------- Contradições ----------

STORY = ("Conhece o Beto?", "Nunca conversei com ele.", "Fiquei em casa.", "Combinei o preço com o Beto.")


@pytest.mark.parametrize("ai", [FakeAI(conflicts={2: [4], 4: [2]}), FakeAI(pairs=[(4, 2)]),
                                FakeAI(conflicts={2: [4]}, pairs=[(2, 4)])])
def test_contradiction_found_either_way_appears_once(ai):
    found = run(make_segments(*STORY), ai)['itens']['contradicoes']
    assert len(found) == 1
    assert [e['texto'] for e in found[0]['trechos']] == [STORY[1], STORY[3]]
    assert found[0]['detalhe'] == "Primeiro diz uma coisa; depois diz outra"


def test_suspicion_rejected_by_the_judgment_is_dropped():
    ai = FakeAI(pairs=[(2, 4), (3, 4)], rejected=["Fiquei em casa"])
    found = run(make_segments(*STORY), ai)['itens']['contradicoes']
    assert [[e['texto'] for e in i['trechos']] for i in found] == [[STORY[1], STORY[3]]]


def test_judgment_sees_the_question_that_came_before():
    ai = FakeAI(pairs=[(2, 4)])
    run(make_segments(*STORY), ai)
    prompt = ai.prompts['julgamento'][0]
    assert 'FALA A: "Nunca conversei com ele." (em resposta a: "Conhece o Beto?")\n' in prompt
    assert 'FALA B: "Combinei o preço com o Beto."\n' in prompt

    # Pergunta transcrita sem "?": a troca de orador mostra que a fala é uma resposta
    ai = FakeAI(pairs=[(2, 3)])
    run(make_segments("O senhor esteve no posto.", "Nem passei perto.", "Fui ao posto.", speakers=["A", "B", "B"]), ai)
    assert 'FALA A: B: "Nem passei perto." (em resposta a: "O senhor esteve no posto.")\n' in ai.prompts['julgamento'][0]
    assert 'FALA B: B: "Fui ao posto."\n' in ai.prompts['julgamento'][0]


def test_invalid_pairs_and_questions_are_not_suspicions():
    ai = FakeAI(conflicts={2: [2], 3: [50]}, pairs=[(1, 4), (0, 2), (3, 3)])
    assert run(make_segments(*STORY), ai)['itens']['contradicoes'] == []
    assert ai.prompts['julgamento'] == []
    assert "as frases 2, 3, 4." in ai.prompts['fala'][0]


def test_long_audio_compares_distant_statements():
    filler = [f"Assunto diferente numero {i} sobre documentos variados." for i in range(200)]
    segments = make_segments("Conhece o Edu?", "Nunca conversei com ele.", *filler, "Combinei tudo com o Edu na oficina.")
    last = len(segments)
    ai = FakeAI(pairs=[(2, last)], pessoas=[item("Edu", 1)])
    report = run(segments, ai, max_chars=2000)

    assert max(len(p) for prompts in ai.prompts.values() for p in prompts) < 2000 + 2500  # texto + instruções
    about_edu = [p for p in ai.prompts['tema'] if 'sobre "Edu"' in p]
    assert len(about_edu) == 1 and "[2] Nunca conversei com ele." in about_edu[0] and f"[{last}] Combinei" in about_edu[0]
    assert ai.prompts['fala'] == []  # fala a fala só em áudio curto
    assert [e['inicio'] for e in report['itens']['contradicoes'][0]['trechos']] == [10.0, (last - 1) * 10.0]
    assert any("Áudio longo" in n for n in report['notas'])


# ---------- Falhas ----------

def test_truncated_answer_splits_the_part_without_losing_sentences():
    segments = make_segments(*[f"Frase número {i} do áudio." for i in range(1, 9)])
    analysed = []

    def ask(prompt, schema):
        if schema is not inv._EXTRACTION:
            return FakeAI()(prompt, schema)
        lines = [line for line in prompt.splitlines() if line.startswith('[')]
        if len(lines) > 2:
            raise inv.AnswerTruncated()
        analysed.extend(lines)
        return {}

    report = run(segments, ask)
    assert len(analysed) == 8
    assert report['notas'] == []


def test_list_at_the_limit_is_treated_as_truncated():
    segments = make_segments(*[f"Falei com a pessoa {i} hoje." for i in range(1, 61)])

    def ask(prompt, schema):
        if schema is not inv._EXTRACTION:
            return FakeAI()(prompt, schema)
        numbers = [int(line[1:line.index(']')]) for line in prompt.splitlines() if line.startswith('[')]
        return {'pessoas': [item(f"pessoa {n}", n) for n in numbers][:inv._MAX_ITEMS]}

    assert len(run(segments, ask)['itens']['pessoas']) == 60


def test_sentence_that_never_fits_is_reported():
    def ask(prompt, schema):
        raise inv.AnswerTruncated()

    report = run(make_segments("Uma frase qualquer.", "Outra frase qualquer."), ask)
    assert any("não pôde ser analisada" in n for n in report['notas'])
    assert any("não puderam ser comparadas" in n for n in report['notas'])


def test_suspicion_without_a_judgment_is_kept():
    ai = FakeAI(pairs=[(2, 4)])

    def ask(prompt, schema):
        if schema is inv._JUDGMENT:
            raise inv.AnswerTruncated()
        return ai(prompt, schema)

    found = run(make_segments(*STORY), ask)['itens']['contradicoes']
    assert "não concluiu" in found[0]['detalhe']


def test_cancel_and_empty_transcript():
    with pytest.raises(TranscriptionCancelled):
        run(make_segments("Uma frase."), FakeAI(), is_cancelled=lambda: True)
    with pytest.raises(ValueError, match="frases com tempo"):
        run([], FakeAI())


# ---------- Relatório ----------

@pytest.fixture
def report():
    segments = make_segments("Falei com <b>Beto</b> & Cia.", "Nunca falei com Beto.", speakers=["A", "B"])
    result = run(segments, FakeAI(conflicts={1: [2]}, pessoas=[item("Beto", 1, 2)]))
    return {**result, 'model_used': "modelo-x"}


def test_text_and_html_reports(report):
    text = inv.to_text(report)
    assert inv.WARNING in text
    assert '[00:00:10] B: “Nunca falei com Beto.”' in text

    html = inv.to_html(report)
    assert "Modelo usado: modelo-x." in text and "Modelo usado: modelo-x." in html
    assert 'href="ouvir:10.0:15.0"' in html
    assert "&lt;b&gt;Beto&lt;/b&gt; &amp; Cia." in html


def test_many_quotes_are_shortened_to_times():
    report = run(make_segments(*["O Beto passou aqui."] * 11), FakeAI(pessoas=[item("Beto", 1)]))
    assert inv.to_text(report).count("“O Beto passou aqui.”") == inv._QUOTES_SHOWN
    assert "Também em: 00:01:20, 00:01:30, 00:01:40" in inv.to_text(report)
    assert inv.to_html(report).count('href="ouvir:') == 11


def test_word_report(report, tmp_path):
    from docx import Document

    path = tmp_path / "analise.docx"
    inv.write_docx(report, {'text': "x", 'segments': [], 'audio_file': "oitiva.opus"}, path)
    doc = Document(str(path))
    content = '\n'.join([p.text for p in doc.paragraphs] + [c.text for t in doc.tables for r in t.rows for c in r.cells])
    for expected in (inv.WARNING, "Possíveis contradições", "[00:00:10] B: “Nunca falei com Beto.”", "modelo-x"):
        assert expected in content


# ---------- Ollama ----------

def test_ollama_sends_the_schema_without_free_reasoning(monkeypatch):
    from speech_scribe.core.ollama_integration import OllamaManager

    manager = OllamaManager()
    ai, calls = FakeAI(pessoas=[item("Marcos", 1)]), []

    def send(model, prompt, temperature, num_predict, num_ctx, response_format=None, think=True):
        calls.append((response_format, think))
        if len(calls) == 1:
            return {'response': '{"pessoas": [{"item": "Mar'}  # cortada
        return {'response': json.dumps(ai(prompt, response_format))}

    monkeypatch.setattr(manager, 'check_service_status', lambda: True)
    monkeypatch.setattr(manager, '_resolve_model', lambda name, kind: name)
    monkeypatch.setattr(manager, '_get_safe_num_ctx', lambda name: 8192)
    monkeypatch.setattr(manager, '_send_generate_request', send)

    result = manager.investigate(make_segments("Falei com o Marcos.", "Ele saiu cedo."), "modelo-x")
    assert result['model_used'] == "modelo-x"
    assert result['itens']['pessoas'][0]['item'] == "Marcos"
    assert all(schema and think is False for schema, think in calls)
