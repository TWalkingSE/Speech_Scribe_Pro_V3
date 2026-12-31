# 🖥️ Referência da CLI

## Uso Geral

```bash
python -m speech_scribe.cli [opções] <comando> [argumentos]
```

## Opções Globais

| Opção | Descrição |
|-------|-----------|
| `--version, -V` | Mostra versão |
| `--verbose, -v` | Modo verboso |
| `--quiet, -q` | Modo silencioso |
| `--json` | Saída em JSON |
| `--help, -h` | Mostra ajuda |

## Comandos

### transcribe (t)

Transcreve arquivos de áudio/vídeo.

```bash
python -m speech_scribe.cli transcribe <arquivos> [opções]
```

**Argumentos:**
- `arquivos`: Um ou mais arquivos (suporta glob: `*.mp3`)

**Opções:**

| Opção | Padrão | Descrição |
|-------|--------|-----------|
| `-m, --model` | `small` | Modelo Whisper, inclusive `large-v3-turbo` |
| `-l, --language` | `auto` | Idioma do áudio |
| `-o, --output` | - | Arquivo ou pasta de saída. É tratado como pasta, e criado, se terminar em barra ou se houver mais de um áudio |
| `-f, --format` | `txt` | Formato: txt, json, srt, vtt, docx, html, csv |
| `--diarize` | - | Habilitar diarização |
| `--speakers` | - | Número de oradores, se conhecido |
| `--timestamps` | - | Incluir tempos em txt, docx e html |
| `--timestamp-mode` | `frase` | Agrupar por `frase`, `paragrafo`, `intervalo` ou `palavra` |
| `--interval` | `30` | Segundos por bloco no modo `intervalo` |
| `--vocabulary` | - | Nomes, siglas e termos do áudio, separados por vírgula |
| `--device` | `auto` | Forçar dispositivo: auto, cpu, cuda |
| `--embed-subtitle` | - | Embutir legenda no vídeo via FFmpeg |
| `--burn-in` / `--no-burn-in` | `--burn-in` | Gravar a legenda na imagem, ou adicioná-la como faixa que o player liga e desliga |
| `--keep-srt` / `--no-keep-srt` | `--keep-srt` | Manter o arquivo SRT ao embutir legenda |

**Exemplos:**

```bash
# Básico
python -m speech_scribe.cli t audio.mp3

# Com opções
python -m speech_scribe.cli t video.mp4 -m large-v3 -l pt -f srt -o legendas/

# Múltiplos arquivos
python -m speech_scribe.cli t *.mp3 -o transcritos/

# Com diarização
python -m speech_scribe.cli t reuniao.mp3 --diarize --timestamps

# Documento Word com o tempo de cada frase
python -m speech_scribe.cli t depoimento.mp3 -m large-v3 -l pt -f docx --timestamps

# Um bloco de texto a cada minuto
python -m speech_scribe.cli t aula.mp3 --timestamps --timestamp-mode intervalo --interval 60

# Embutir legenda diretamente no vídeo
python -m speech_scribe.cli t video.mp4 -f srt --embed-subtitle
```

Com `--timestamps`, cada linha do TXT sai como `[00:00:03 - 00:00:07] Orador 1: texto`. Sem a opção, o TXT traz só o texto corrido.

Os curingas (`*.mp3`) também funcionam no PowerShell e no Prompt de Comando.

---

### analyze (a)

Analisa texto transcrito.

```bash
python -m speech_scribe.cli analyze <arquivo> [opções]
```

**Argumentos:**
- `arquivo`: Arquivo de texto para analisar

**Opções:**

| Opção | Descrição |
|-------|-----------|
| `--sentiment` | Análise de sentimento |
| `--keywords` | Extração de palavras-chave |
| `--entities` | Extração de entidades |
| `--summary` | Gerar resumo |
| `--topics` | Identificar tópicos |
| `--all` | Todas as análises |
| `--ollama` | Incluir bloco de análise via Ollama |
| `--ollama-model` | Forçar modelo específico do Ollama |
| `-o, --output` | Arquivo de saída |

**Exemplos:**

```bash
# Análise completa
python -m speech_scribe.cli a texto.txt --all

# Análises específicas
python -m speech_scribe.cli a texto.txt --sentiment --keywords

# Com Ollama
python -m speech_scribe.cli a texto.txt --all --ollama --ollama-model llama3.2:3b

# Saída JSON e arquivo ao mesmo tempo
python -m speech_scribe.cli a texto.txt --all --json -o analise.json
```

Quando `--json` é usado, o resultado continua sendo impresso no stdout. Se `-o` também for informado, o mesmo JSON é salvo em arquivo.

---

### batch (b)

Processa múltiplos arquivos em lote com um único modelo carregado na memória.

```bash
python -m speech_scribe.cli batch <arquivos> [opções]
```

**Opções:**

| Opção | Padrão | Descrição |
|-------|--------|-----------|
| `-m, --model` | `small` | Modelo Whisper |
| `-l, --language` | `auto` | Idioma |
| `-o, --output` | - | Arquivo TXT consolidado ou diretório de saída |
| `-w, --workers` | `2` | Opção aceita, mas o fluxo atual da CLI processa arquivos em sequência |
| `--analyze` | - | Opção reservada; não altera a saída consolidada atual |
| `--embed-subtitle` | - | Embute legendas em vídeos transcritos via FFmpeg |
| `--timestamps`, `--timestamp-mode`, `--interval`, `--vocabulary` | - | Iguais às de `transcribe` |

**Exemplos:**

```bash
# Batch simples
python -m speech_scribe.cli b audios/*.mp3 -o transcricoes_lote.txt

# Salvar em diretório (gera nome consolidado automaticamente)
python -m speech_scribe.cli b *.mp3 -o resultados/

# Embutindo legenda em vídeos do lote
python -m speech_scribe.cli b *.mp4 --embed-subtitle -o lote_videos.txt
```

O comando `batch` atual gera um único arquivo TXT consolidado contendo as transcrições bem-sucedidas do lote.

---

### status (s)

Verifica status do sistema.

```bash
python -m speech_scribe.cli status [opções]
```

**Opções:**

| Opção | Descrição |
|-------|-----------|
| `--hardware` | Info de hardware |
| `--dependencies` | Verificar dependências |
| `--ollama` | Status do Ollama |
| `--all` | Mostrar tudo |

**Exemplos:**

```bash
# Status completo
python -m speech_scribe.cli s --all

# Apenas hardware
python -m speech_scribe.cli s --hardware

# JSON para scripts
python -m speech_scribe.cli s --all --json
```

## Códigos de Saída

| Código | Significado |
|--------|-------------|
| `0` | Sucesso |
| `1` | Erro geral, ou pelo menos um arquivo não transcrito |
| `130` | Cancelado pelo usuário (Ctrl+C) |

## Integração com Scripts

### Bash

```bash
#!/bin/bash
for file in audios/*.mp3; do
    python -m speech_scribe.cli t "$file" -o transcritos/ --json
done
```

### PowerShell

```powershell
Get-ChildItem *.mp3 | ForEach-Object {
    python -m speech_scribe.cli t $_.FullName -o transcritos/ --json
}
```

### Python

```python
import subprocess
import json

result = subprocess.run(
    ['python', '-m', 'speech_scribe.cli', 'status', '--all', '--json'],
    capture_output=True, text=True
)
status = json.loads(result.stdout)
print(f"GPU disponível: {status['hardware']['cuda_functional']}")
```
